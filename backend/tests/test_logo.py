"""shared/logo.py: one decoder of the logo for Excel and e-mail, safe against what a user can upload."""
import base64
import io

import pytest
from PIL import Image

from app.shared.logo import BOX, logo_png


def _url(size, mode="RGB", fmt="PNG"):
    buf = io.BytesIO()
    Image.new(mode, size).save(buf, format=fmt)
    return f"data:image/{fmt.lower()};base64," + base64.b64encode(buf.getvalue()).decode()


def test_logo_becomes_a_small_png():
    png, w, h = logo_png(_url((3000, 1000), "P"))
    assert (w, h) == (600, 200) and h <= BOX[1] and Image.open(io.BytesIO(png)).size == (600, 200)
    assert logo_png(_url((90, 30), fmt="JPEG"))[1:] == (90, 30)                # never enlarged


@pytest.mark.parametrize("value", [None, "", "junk", "data:image/svg+xml;base64,PHN2Zy8+", "data:image/png;base64,AAAA", _url((4000, 2001), "1")])
def test_no_logo_for_svg_broken_or_huge_pictures(value):
    assert logo_png(value) is None
