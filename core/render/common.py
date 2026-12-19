"""绘图公共部分：字体加载与 PNG 压缩。"""

from __future__ import annotations

import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageFont

FONT_DIR = Path(__file__).parent / "fonts"
CJK_FONT = FONT_DIR / "NotoSerifSC-Bold-subset.otf"
CHESS_FONT = FONT_DIR / "DejaVuSans-Bold-subset.ttf"


@lru_cache(maxsize=16)
def font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def to_png(image: Image.Image) -> bytes:
    """量化成调色板 PNG，体积通常在几十 KB。"""
    buf = io.BytesIO()
    image.quantize(colors=96).save(buf, "PNG", optimize=True)
    return buf.getvalue()
