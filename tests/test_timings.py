from core import render


def test_line_timings_match_the_voice(monkeypatch, tmp_path):
    monkeypatch.setattr(render.paths, "WORK", str(tmp_path))
    seen = {}

    def fake_voice(segments, work, cfg, base):
        seen["segments"] = segments
        return "v.wav", [(0.0, 2.0), (2.0, 5.5)], [
            {"text": "MCP", "start": 0.2, "end": 0.6, "seg": 0},
            {"text": "kya", "start": 2.4, "end": 2.7, "seg": 1}]

    monkeypatch.setattr(render.tts, "make_voice", fake_voice)
    script = {"id": "abc", "hook": "MCP hai kya?", "lines": ["kya hai ye"], "cta": ""}
    parts = render.line_timings(script, {"tts_engine": "edge"}, {})
    assert seen["segments"] == ["MCP hai kya?", "kya hai ye"]
    assert parts == [
        {"part": 0, "text": "MCP hai kya?", "start": 0.0, "end": 2.0, "duration": 2.0,
         "words": [{"text": "MCP", "at": 0.2, "end": 0.6}]},
        {"part": 1, "text": "kya hai ye", "start": 2.0, "end": 5.5, "duration": 3.5,
         "words": [{"text": "kya", "at": 0.4, "end": 0.7}]},
    ]


def test_line_timings_can_keep_the_voice(monkeypatch, tmp_path):
    monkeypatch.setattr(render.paths, "WORK", str(tmp_path / "work"))

    def fake_voice(segments, work, cfg, base):
        v = f"{work}/voice.wav"
        open(v, "wb").write(b"RIFFfake")
        return v, [(0.0, 1.0)], []

    monkeypatch.setattr(render.tts, "make_voice", fake_voice)
    out = tmp_path / "keep" / "voice.wav"
    render.line_timings({"id": "a", "hook": "hi", "lines": [], "cta": ""}, {}, {}, voice_out=str(out))
    assert out.read_bytes() == b"RIFFfake"
