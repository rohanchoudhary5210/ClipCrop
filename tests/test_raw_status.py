from core.raw.match import Take
from core.raw.status import frame_status

T = Take(0, 1, 0.0, 1.0, 1.0)


def test_frame_status():
    assert frame_status([], None) == "⚠ not found"
    assert frame_status([T], None) == "take found"
    assert frame_status([T, T], None) == "take 2 of 2"
    assert frame_status([T, T], 0) == "take 1 of 2"
    assert frame_status([T, T], 7) == "take 2 of 2"  # a stale choice falls back to the last take, as pick() does
