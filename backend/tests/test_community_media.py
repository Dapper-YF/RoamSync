from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from PIL import ExifTags, Image, TiffImagePlugin
import pytest

from app.community import media
from app.community import governance


def test_normalization_applies_orientation_and_strips_gps():
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6
    rational = TiffImagePlugin.IFDRational
    exif[ExifTags.Base.GPSInfo] = {
        ExifTags.GPS.GPSLatitudeRef: "N",
        ExifTags.GPS.GPSLatitude: (rational(34), rational(15), rational(0)),
        ExifTags.GPS.GPSLongitudeRef: "E",
        ExifTags.GPS.GPSLongitude: (rational(108), rational(56), rational(0)),
    }
    original = BytesIO()
    with Image.new("RGB", (2000, 800), "red") as photo:
        photo.save(original, "JPEG", exif=exif)
    with Image.open(original) as photo:
        assert photo.getexif().get_ifd(ExifTags.IFD.GPSInfo)[ExifTags.GPS.GPSLatitudeRef] == "N"

    data, width, height = media._normalize_image(original.getvalue())
    assert (width, height) == (640, 1600)
    with Image.open(BytesIO(data)) as photo:
        assert photo.size == (width, height)
        assert photo.format == "JPEG"
        assert not photo.getexif()


@pytest.mark.parametrize("content", [b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"fake jpeg"])
def test_rejects_file_whose_content_is_not_a_supported_image(content):
    with pytest.raises(HTTPException) as invalid:
        media._normalize_image(content)
    assert invalid.value.status_code == 422
    assert invalid.value.detail["code"] == "community_media_invalid_image"


def test_upload_http_rejects_svg_with_jpeg_content_type(monkeypatch, tmp_path):
    app = FastAPI()
    app.include_router(media.router)
    app.state.auth_service = SimpleNamespace(rate=AsyncMock())
    db = SimpleNamespace(rollback=AsyncMock(), commit=AsyncMock())
    app.dependency_overrides[media.get_session] = lambda: db
    app.dependency_overrides[media._signed_owner] = uuid4
    monkeypatch.setattr(governance, "ensure_can_contribute", AsyncMock())
    monkeypatch.setattr(media, "uploads_enabled", lambda: True)
    monkeypatch.setattr(media, "private_store", lambda: media.PrivateMediaStore(tmp_path))

    with TestClient(app) as client:
        response = client.post("/api/v1/community/media", content=b"<svg/>", headers={"Content-Type": "image/jpeg"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "community_media_invalid_image"
    db.commit.assert_not_called()
    assert list(tmp_path.iterdir()) == []


def test_rejects_animated_webp():
    original = BytesIO()
    with Image.new("RGB", (16, 16), "red") as one, Image.new("RGB", (16, 16), "blue") as two:
        one.save(original, "WEBP", save_all=True, append_images=[two], duration=75, loop=0)

    with pytest.raises(HTTPException) as invalid:
        media._normalize_image(original.getvalue())
    assert invalid.value.detail["code"] == "community_media_dimensions"


def test_rejects_image_over_pixel_limit_before_reencode(monkeypatch):
    monkeypatch.setattr(media, "IMAGE_PIXELS", 200)
    original = BytesIO()
    with Image.new("RGB", (15, 15)) as photo:
        photo.save(original, "PNG")

    with pytest.raises(HTTPException) as invalid:
        media._normalize_image(original.getvalue())
    assert invalid.value.detail["code"] == "community_media_dimensions"


def test_private_store_uses_unique_names_and_validates_read_length(tmp_path):
    storage = media.PrivateMediaStore(tmp_path)
    image_id = uuid4()
    storage.write(image_id, b"123")
    with pytest.raises(FileExistsError):
        storage.write(image_id, b"overwrite")
    assert storage.read(image_id, 3) == b"123"
    with pytest.raises(OSError):
        storage.read(image_id, 2)
    storage.delete(image_id)
    with pytest.raises(FileNotFoundError):
        storage.read(image_id, 3)
