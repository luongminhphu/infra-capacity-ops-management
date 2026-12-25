"""The company logo (a data: URL of Cài đặt → Thương hiệu, or one typed for a sizing) as a small PNG for Excel and e-mail."""
import base64
import functools
import io
from typing import Optional, Tuple

MAX_PIXELS = 8_000_000                 # checked before decoding: a few hundred KB can unpack to hundreds of MB
BOX = (960, 200)                       # sharp at twice the largest size shown


@functools.lru_cache(maxsize=4)
def logo_png(data_url: Optional[str]) -> Optional[Tuple[bytes, int, int]]:
    """(PNG, width, height); None for no logo, SVG, or anything unreadable or too large: a bad logo never stops a file or a mail."""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(base64.b64decode(data_url.split(";base64,", 1)[1])), formats=("PNG", "JPEG", "WEBP"))
        if im.width * im.height > MAX_PIXELS:
            return None
        im = im.convert("RGBA")
        im.thumbnail(BOX)
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue(), im.width, im.height
    except Exception:  # noqa: BLE001
        return None
