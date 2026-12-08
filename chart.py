"""Render lightweight PT trend charts with Pillow."""

from __future__ import annotations

import io
from pathlib import Path

from .models import PtHistory

_CJK_FONT_CANDIDATES = (
    # Windows
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    # Linux (Noto / WenQuanYi / Droid)
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    # macOS
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
)

_LATIN_FONT_CANDIDATES = (
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
)


def _find_font_path(candidates: tuple[str, ...]) -> str | None:
    for raw in candidates:
        if Path(raw).is_file():
            return raw
    return None


def _load_fonts():
    from PIL import ImageFont

    cjk_path = _find_font_path(_CJK_FONT_CANDIDATES)
    if cjk_path:
        return (
            True,
            ImageFont.truetype(cjk_path, 28),
            ImageFont.truetype(cjk_path, 18),
            ImageFont.truetype(cjk_path, 15),
        )
    latin_path = _find_font_path(_LATIN_FONT_CANDIDATES)
    if latin_path:
        return (
            False,
            ImageFont.truetype(latin_path, 26),
            ImageFont.truetype(latin_path, 17),
            ImageFont.truetype(latin_path, 14),
        )
    default = ImageFont.load_default()
    return False, default, default, default


def _ascii_safe(text: str) -> str:
    cleaned = "".join(ch if 32 <= ord(ch) < 127 else "" for ch in text).strip()
    return cleaned or "Player"


def render_pt_chart(history: PtHistory) -> bytes:
    """Render a PNG PT trend chart from a chronological PtHistory."""
    from PIL import Image, ImageDraw

    if history.count <= 0:
        raise ValueError("No match records to render")

    width, height = 960, 540
    bg = (15, 23, 42, 255)
    card_bg = (30, 41, 59, 255)
    grid_color = (51, 65, 85, 255)
    zero_color = (148, 163, 184, 180)
    text_main = (241, 245, 249, 255)
    text_muted = (148, 163, 184, 255)

    net = history.net_pt
    line_color = (34, 197, 94, 255) if net >= 0 else (239, 68, 68, 255)
    fill_color = (34, 197, 94, 48) if net >= 0 else (239, 68, 68, 48)

    has_cjk, font_title, font_sub, font_small = _load_fonts()

    img = Image.new("RGBA", (width, height), bg)
    draw = ImageDraw.Draw(img, "RGBA")

    # Outer card panel
    draw.rounded_rectangle(
        (24, 20, width - 24, height - 20),
        radius=18,
        fill=card_bg,
        outline=(71, 85, 105, 180),
        width=1,
    )

    # Header
    if has_cjk:
        mode_text = "三麻" if history.three_player else "四麻"
        level_part = f" · {history.current_level}" if history.current_level else ""
        title = f"{history.nickname}  {mode_text} PT 走势{level_part}"
        subtitle = (
            f"近 {history.count} 场净变动 {net:+d} PT"
            f"   均顺 {history.avg_rank:.2f}"
            f"   近期顺位 {history.recent_ranks}"
        )
    else:
        mode_text = "3P" if history.three_player else "4P"
        title = f"{_ascii_safe(history.nickname)}  {mode_text} PT Trend"
        subtitle = (
            f"Last {history.count} games: {net:+d} PT"
            f"   Avg Rank: {history.avg_rank:.2f}"
            f"   Recent: {history.recent_ranks}"
        )

    draw.text((52, 40), title, fill=text_main, font=font_title)
    draw.text((52, 80), subtitle, fill=text_muted, font=font_sub)

    # Chart bounding box
    left, top, right, bottom = 92, 126, width - 56, height - 92
    plot_w = right - left
    plot_h = bottom - top

    pts = history.cumulative_pts
    y_min = min(pts)
    y_max = max(pts)
    span = max(y_max - y_min, 40)
    pad = max(int(span * 0.14), 10)
    lo = y_min - pad
    hi = y_max + pad
    if hi == lo:
        hi += 10
        lo -= 10

    def to_xy(index: int, value: int) -> tuple[float, float]:
        x = left + (index / max(len(pts) - 1, 1)) * plot_w
        y = bottom - ((value - lo) / (hi - lo)) * plot_h
        return x, y

    # Horizontal grid lines (5 steps)
    steps = 4
    for step in range(steps + 1):
        val = lo + (hi - lo) * (step / steps)
        y = bottom - (step / steps) * plot_h
        draw.line((left, y, right, y), fill=grid_color, width=1)
        label = f"{int(round(val)):+d}" if abs(val) >= 0.5 else "0"
        draw.text((40, y - 8), label, fill=text_muted, font=font_small)

    # Zero baseline (dashed)
    if lo <= 0 <= hi:
        _, y0 = to_xy(0, 0)
        x_cur = float(left)
        while x_cur < right:
            x_end = min(x_cur + 10.0, float(right))
            draw.line((x_cur, y0, x_end, y0), fill=zero_color, width=2)
            x_cur += 18.0

    coords = [to_xy(i, val) for i, val in enumerate(pts)]

    # Shaded area toward zero baseline (or bottom)
    base_y = to_xy(0, 0)[1] if lo <= 0 <= hi else float(bottom)
    poly = [(coords[0][0], base_y), *coords, (coords[-1][0], base_y)]
    draw.polygon(poly, fill=fill_color)

    # Trend polyline
    draw.line(coords, fill=line_color, width=4, joint="curve")

    # Data point dots when count is moderate
    if len(coords) <= 60:
        for cx, cy in coords[1:]:
            draw.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=line_color)

    # Highlight latest point
    last_x, last_y = coords[-1]
    draw.ellipse(
        (last_x - 6, last_y - 6, last_x + 6, last_y + 6),
        fill=text_main,
        outline=line_color,
        width=3,
    )
    end_label = f"{pts[-1]:+d}"
    label_x = min(last_x - 24, right - 54)
    label_y = max(top + 4, last_y - 28)
    draw.text((label_x, label_y), end_label, fill=text_main, font=font_small)

    # Footer: rank distribution + peak/trough
    peak = max(pts)
    trough = min(pts)
    if has_cjk:
        dist = "  ".join(f"{i + 1}位:{c}" for i, c in enumerate(history.rank_counts))
        footer = f"顺位分布  {dist}     区间峰值 {peak:+d} PT   谷值 {trough:+d} PT"
    else:
        suffix = ("1st", "2nd", "3rd", "4th")
        dist = "  ".join(f"{suffix[i]}:{c}" for i, c in enumerate(history.rank_counts))
        footer = f"Ranks  {dist}     Peak {peak:+d} PT   Low {trough:+d} PT"
    draw.text((52, height - 64), footer, fill=text_muted, font=font_sub)

    out = io.BytesIO()
    img.convert("RGB").save(out, format="PNG", optimize=True)
    return out.getvalue()
