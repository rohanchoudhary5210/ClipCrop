"""The colours and the text of a video made from footage."""
from ..captions import _ass_color, _esc, _ts

RANGES = {"light": (-0.3, 0.3), "contrast": (-0.3, 0.5), "sat": (-1, 0.8), "warm": (-1, 1), "teal": (0, 1), "lift": (0, 0.15),
          "grain": (0, 20), "vignette": (0, 1)}
LOOKS = {"none": {}, "natural": {"contrast": 0.04, "sat": 0.06},
         "warm": {"contrast": 0.05, "sat": 0.1, "warm": 0.5},
         "golden": {"contrast": 0.08, "sat": 0.12, "warm": 0.9, "vignette": 0.3},
         "cool": {"contrast": 0.06, "sat": -0.05, "warm": -0.5},
         "teal-orange": {"contrast": 0.12, "sat": 0.1, "warm": 0.35, "teal": 0.7, "vignette": 0.3},
         "vivid": {"contrast": 0.1, "sat": 0.35},
         "film": {"contrast": 0.04, "sat": -0.12, "warm": 0.25, "teal": 0.3, "lift": 0.05, "grain": 7, "vignette": 0.3},
         "faded": {"contrast": -0.06, "sat": -0.2, "warm": 0.15, "lift": 0.09},
         "moody": {"light": -0.06, "contrast": 0.18, "sat": -0.2, "teal": 0.5, "vignette": 0.6},
         "bw": {"contrast": 0.18, "sat": -1, "grain": 6}}

PLACES = ("middle", "top", "low")
TEXTS = {  # font, size, capitals, letter spacing, outline, shadow, the rest of the ASS style (bold, italic)
    "clean": ("Segoe UI Semibold", 92, False, 0, 4, 0, (0, 0)),
    "bold": ("Arial Black", 112, True, 0, 7, 2, (0, 0)),
    "stamp": ("Bahnschrift", 72, True, 12, 4, 0, (-1, 0)),
    "handwritten": ("Segoe Script", 100, False, 0, 4, 0, (-1, 0)),
    "typewriter": ("Courier New", 60, False, 0, 14, 0, (-1, 0)),  # its outline is the box behind it
    "cinema": ("Georgia", 108, False, 4, 4, 0, (0, -1))}
SOLID = ("bold", "typewriter")  # the outline of the others is a soft shade, so they can be read over a bright sky too


def numbers(look):
    """A look by its name, or its own numbers. Raises ValueError."""
    if isinstance(look, str) and look in LOOKS:
        return LOOKS[look]
    if not isinstance(look, dict):
        raise ValueError(f"look must be one of {', '.join(LOOKS)}, or numbers for {', '.join(RANGES)}")
    for k, v in look.items():
        if k not in RANGES or isinstance(v, bool) or not isinstance(v, (int, float)) or not RANGES[k][0] <= v <= RANGES[k][1]:
            raise ValueError("look: " + (f"{k} must be from {RANGES[k][0]:g} to {RANGES[k][1]:g}" if k in RANGES else
                                         f"{k} is unknown, there are {', '.join(RANGES)}"))
    return look


def colour(look, strength=1.0):
    """The look as FFmpeg filters ("" = leave the picture alone)."""
    g = {k: v * strength for k, v in numbers(look).items()}
    get = lambda k: g.get(k, 0)
    out = []
    if get("light") or get("contrast") or get("sat"):
        out.append(f"eq=brightness={get('light') / 2:.3f}:contrast={1 + get('contrast'):.3f}:saturation={max(1 + get('sat'), 0):.3f}")
    if get("warm") or get("teal"):
        w, t = get("warm"), get("teal")
        out.append(f"colorbalance=rs={-0.12 * t:.3f}:gs={0.02 * t:.3f}:bs={0.1 * t:.3f}:rm={0.1 * w:.3f}:bm={-0.1 * w:.3f}"
                   f":rh={0.06 * w + 0.05 * t:.3f}:bh={-0.07 * w - 0.05 * t:.3f}")
    if get("lift"):
        out.append(f"curves=master='0/{get('lift'):.3f} 1/{1 - get('lift') / 2:.3f}'")
    if get("vignette"):
        out.append(f"vignette=a={0.5 * get('vignette'):.3f}")
    if get("grain") >= 1:
        out.append(f"noise=alls={round(get('grain'))}:allf=t")
    return ",".join(out)


def subtitles(texts, style, size, fps):
    """The texts of the video as an .ass file. size: (width, height)."""
    w, h = size
    k = min(w, h) / 1080
    rows = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
            "[V4+ Styles]", "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding"]
    white, side = _ass_color("FFFFFF"), int(w * 0.08)
    for name, (font, px, _, spacing, outline, shadow, (bold, italic)) in TEXTS.items():
        box = name == "typewriter"
        rows.append(f"Style: {name},{font},{px * k:.0f},{white},{white},{'&H40000000' if box else '&H00000000' if name in SOLID else '&H60000000'},&H70000000,{bold},{italic},0,0,100,100,"
                    f"{spacing * k:.0f},0,{3 if box else 1},{outline * k:.0f},{shadow * k:.0f},5,{side},{side},0,1")
    rows += ["", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for t in texts:
        name = t["style"] or style
        words = t["text"].upper() if TEXTS[name][2] else t["text"]
        words = "\\N".join(_esc(line) for line in words.split("\n"))
        y = h * {"top": 0.16, "middle": 0.5, "low": 0.74}[t["place"]]  # low: above the buttons Instagram draws over a reel
        show = "\\fscx82\\fscy82\\t(0,120,\\fscx100\\fscy100)\\fad(60,100)" if name == "bold" else "\\fad(200,200)" + ("" if name in SOLID else f"\\blur{5 * k:.0f}")
        rows.append(f"Dialogue: 0,{_ts(t['start'] / fps)},{_ts(t['end'] / fps)},{name},,0,0,0,,{{\\pos({w // 2},{y:.0f}){show}}}{words}")
    return "\n".join(rows) + "\n"
