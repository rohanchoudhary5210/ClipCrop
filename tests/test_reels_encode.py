"""Encoder choice and quality presets."""

from __future__ import annotations

from unittest.mock import patch

from creatoros.reels import ReelError
from creatoros.reels import encode
from creatoros.reels.encode import pick_encoder, video_args


def test_explicit_encoder_is_kept():
    assert pick_encoder("libx264") == "libx264" and pick_encoder("h264_nvenc") == "h264_nvenc"


def test_auto_falls_back_to_cpu_when_nvenc_fails():
    encode._nvenc_works.cache_clear()
    try:
        with patch("creatoros.reels.encode.run_tool", side_effect=ReelError("no gpu")):
            assert pick_encoder("auto") == "libx264"
        encode._nvenc_works.cache_clear()
        with patch("creatoros.reels.encode.run_tool"):
            assert pick_encoder("auto") == "h264_nvenc"
    finally:
        encode._nvenc_works.cache_clear()


def test_video_args_by_quality_and_stage():
    best = video_args("libx264", "best")
    assert best[:6] == ["-c:v", "libx264", "-preset", "slow", "-crf", "16"] and "-maxrate" in best
    nv = video_args("h264_nvenc", "standard")
    assert nv[nv.index("-cq") + 1] == "23" and nv[nv.index("-preset") + 1] == "p4"
    inter = video_args("libx264", "standard", final=False)
    assert inter[inter.index("-crf") + 1] == "12" and "-maxrate" not in inter
    assert all(a[-2:] == ["-pix_fmt", "yuv420p"] for a in (best, nv, inter))
