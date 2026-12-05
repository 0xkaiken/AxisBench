"""Feedback attachments must not be usable as a decompression bomb.

A 5 MB PNG can describe a gigapixel canvas; the byte limit alone does not
bound what decoding it costs.
"""

from __future__ import annotations

import io

import pytest
from PIL import Image

from backend import feedback as fb


def _png(width: int, height: int) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (12, 34, 56)).save(buffer, "PNG")
    return buffer.getvalue()


def test_pixel_count_is_read_from_the_header():
    assert fb.image_pixel_count(_png(7, 5)) == 35


def test_pixel_count_treats_an_unreadable_file_as_unknown():
    assert fb.image_pixel_count(b"not an image") is None


def test_prepare_images_rejects_an_image_over_the_pixel_budget(monkeypatch):
    monkeypatch.setattr(fb, "MAX_IMAGE_PIXELS", 16)

    with pytest.raises(fb.FeedbackError) as excinfo:
        fb.prepare_images([("big.png", _png(10, 10))])

    assert excinfo.value.code == "image_too_large"


def test_prepare_images_accepts_an_image_within_the_budget(monkeypatch):
    monkeypatch.setattr(fb, "MAX_IMAGE_PIXELS", 1_000)

    prepared = fb.prepare_images([("ok.png", _png(10, 10))])

    assert len(prepared) == 1
    assert prepared[0].content_type == "image/png"
