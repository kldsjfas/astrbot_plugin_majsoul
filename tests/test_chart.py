import io

import pytest
from astrbot_plugin_majsoul.chart import render_pt_chart
from astrbot_plugin_majsoul.models import MatchRecord, PtHistory
from PIL import Image


def _sample_history(*, three_player: bool = False, positive: bool = True) -> PtHistory:
    deltas = (65, -35, 110, -20, 80) if positive else (-95, 25, -130, -40, 15)
    ranks = (1, 3, 1, 2, 1) if positive else (4, 2, 4, 3, 2)
    if three_player:
        ranks = tuple(min(r, 3) for r in ranks)
    records = tuple(
        MatchRecord(
            uuid=f"match-{idx}",
            end_time=1_700_000_000_000 + idx * 3_600_000,
            rank=ranks[idx],
            score=35000 + deltas[idx] * 100,
            grading_score=deltas[idx],
            level_name="雀圣1",
        )
        for idx in range(len(deltas))
    )
    return PtHistory(
        nickname="测试玩家",
        records=records,
        three_player=three_player,
    )


def test_render_pt_chart_produces_valid_png():
    for three_player in (False, True):
        for positive in (True, False):
            history = _sample_history(three_player=three_player, positive=positive)
            png = render_pt_chart(history)
            assert png.startswith(b"\x89PNG\r\n\x1a\n")
            with Image.open(io.BytesIO(png)) as img:
                assert img.size == (960, 540)
                assert img.mode == "RGB"


def test_render_pt_chart_rejects_empty_history():
    empty = PtHistory(nickname="空玩家", records=())
    with pytest.raises(ValueError):
        render_pt_chart(empty)
