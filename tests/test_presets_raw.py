from core import presets


def test_saved_style_never_carries_a_recording():
    # review I4: applying a saved look must not turn other reels into raw reels of this recording
    st = {"font": "Arial", "mode": "raw", "recording": "C:/a.mp4", "layout": "me", "facecam": "C:/c.mp4",
          "facecam_offset": 0.5, "raw_takes": [{"take": 1}], "raw_heard": ["x"], "raw_tidy": False, "face": ["full"]}
    assert presets.look_only(st) == {"font": "Arial"}
