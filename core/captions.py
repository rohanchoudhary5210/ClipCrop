"""Builds the .ass subtitle file: word-by-word highlighted captions, hook title, page watermark."""


def _ass_color(hex_rgb, alpha="00"):
    h = hex_rgb.strip("#").upper().rjust(6, "0")
    return f"&H{alpha}{h[4:6]}{h[2:4]}{h[0:2]}"


def _ts(t):
    t = max(t, 0)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _esc(text):
    return text.replace("{", "(").replace("}", ")").replace("\\", "/").replace("\n", " ")


def _srt_ts(t):
    ms = int(round(max(t, 0) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_srt(words, seg_times, cfg, out_path):
    """A plain .srt subtitle file (a few words per line), for YouTube / Facebook captions."""
    per = max(1, int(cfg.get("caption_words_per_chunk", 3))) * 2
    hide = cfg.get("cap_hide") or []
    chunks, cur = [], []
    for w in words:
        if w["seg"] < len(hide) and hide[w["seg"]]:
            continue
        if cur and (len(cur) >= per or w["seg"] != cur[-1]["seg"]):
            chunks.append(cur)
            cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    out = []
    for n, ch in enumerate(chunks, 1):
        end = max(ch[-1]["end"], ch[0]["start"] + 0.4)
        if n < len(chunks):
            end = min(end + 0.2, chunks[n][0]["start"])
        out.append(f"{n}\n{_srt_ts(ch[0]['start'])} --> {_srt_ts(end)}\n{' '.join(w['text'] for w in ch)}\n")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))


def build(words, seg_times, hook, total, cfg, out_path):
    font = cfg.get("font", "Arial Black")
    size = int(cfg.get("caption_size", 90))
    col = _ass_color(cfg.get("caption_color", "FFFFFF"))
    hi = _ass_color(cfg.get("highlight_color", "FFE600")).replace("&H00", "&H", 1)  # override tags use &HBBGGRR
    y = int(cfg.get("caption_y", 1250))
    per = max(1, int(cfg.get("caption_words_per_chunk", 3)))
    upper = cfg.get("caption_uppercase", True)
    outline = max(0, min(int(cfg.get("caption_outline", 7) or 0), 16))
    boxed = bool(cfg.get("caption_box", False))
    hide = cfg.get("cap_hide") or []      # per part: True = no captions for that part
    ys = cfg.get("cap_ys") or []          # per part: own caption height (0 / None = reel default)
    # boxed: words sit on a dark box (BorderStyle 3, the outline size becomes the box padding)
    if boxed:
        cap_style = (f"Style: Cap,{font},{size},{col},{col},&H60000000,&H60000000,-1,0,0,0,100,100,0,0,3,"
                     f"{max(outline, 10)},0,5,60,60,0,1")
    else:
        cap_style = (f"Style: Cap,{font},{size},{col},{col},&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,"
                     f"{outline},{3 if outline else 0},5,60,60,0,1")

    lines = [
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920", "WrapStyle: 0",
        "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding",
        cap_style,
        f"Style: Hook,{font},70,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,3,18,0,8,70,70,230,1",
        f"Style: Mark,{font},38,&H40FFFFFF,&H40FFFFFF,&H60000000,&H00000000,-1,0,0,0,100,100,0,0,1,2,0,2,40,40,120,1",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    if cfg.get("show_hook_text", True) and seg_times:
        end = max(seg_times[0][1], 2.5)
        lines.append(f"Dialogue: 1,{_ts(0)},{_ts(end)},Hook,,0,0,0,,{{\\fad(150,200)}}{_esc(hook)}")

    if cfg.get("show_watermark", True) and cfg.get("page_name"):
        lines.append(f"Dialogue: 0,{_ts(0)},{_ts(total)},Mark,,0,0,0,,{_esc(cfg['page_name'])}")

    # group words into chunks, never crossing a segment boundary
    chunks, cur = [], []
    for w in words:
        if cur and (len(cur) >= per or w["seg"] != cur[-1]["seg"]):
            chunks.append(cur)
            cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)

    for ci, chunk in enumerate(chunks):
        seg = chunk[-1]["seg"]
        if seg < len(hide) and hide[seg]:
            continue
        cy = int(ys[seg]) if seg < len(ys) and ys[seg] else y
        seg_end = seg_times[seg][1] - 0.05
        nxt = chunks[ci + 1][0]["start"] if ci + 1 < len(chunks) else total
        chunk_end = min(max(chunk[-1]["end"] + 0.25, chunk[-1]["end"]), nxt, seg_end + 0.05)
        texts = [_esc(w["text"].upper() if upper else w["text"]) for w in chunk]
        for wi, w in enumerate(chunk):
            start = w["start"]
            end = chunk[wi + 1]["start"] if wi + 1 < len(chunk) else chunk_end
            if end <= start:
                end = start + 0.08
            parts = []
            for k, t in enumerate(texts):
                if k == wi:
                    parts.append(f"{{\\c{hi}&\\fscx112\\fscy112}}{t}{{\\r}}")
                else:
                    parts.append(t)
            pop = "{\\t(0,80,\\fscx104\\fscy104)}" if wi == 0 else ""
            lines.append(f"Dialogue: 2,{_ts(start)},{_ts(end)},Cap,,0,0,0,,{{\\pos(540,{cy})}}{pop}{' '.join(parts)}")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
