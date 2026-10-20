"""Validated Meshy 7.1 four-view request; never performs a paid API call.

Source bytes stay in-memory using official data URIs, not public image URLs.
Ultra 2k geometry is independent of 8k PBR texture resolution.
"""
from __future__ import annotations

import base64
import hashlib
import io
from dataclasses import dataclass
from typing import Literal
from PIL import Image, UnidentifiedImageError

ENDPOINT = "https://api.meshy.ai/openapi/v1/multi-image-to-3d"
MODEL = "meshy-7.1"
MIMES = frozenset(("image/png", "image/jpeg"))
MAX_IMAGE_BYTES = 20_000_000
MAX_TOTAL_BYTES = 40_000_000
ESTIMATED_CREDITS = 40  # 35 8K-texture + 5 Ultra, Meshy API pricing Oct 2026


class MultiViewAdmissionError(ValueError):
    pass


@dataclass(frozen=True)
class PrivateImage:
    content: bytes
    mime_type: str
    view: Literal["front", "three_quarter", "left", "right", "back"]


@dataclass(frozen=True)
class PreparedMultiView:
    provider: str
    endpoint: str
    model: str
    image_count: int
    source_sha256: tuple[str, ...]
    ordered_views: tuple[str, ...]
    geometry_resolution: str
    texture_resolution: str
    credits_estimate: int
    status: str = "DRY_RUN_UNBILLED"


def _digest_valid_image(image: PrivateImage) -> str:
    if not isinstance(image, PrivateImage) or image.mime_type not in MIMES:
        raise MultiViewAdmissionError("Unsupported image MIME")
    data = image.content
    if type(data) is not bytes or not 128 <= len(data) <= MAX_IMAGE_BYTES:
        raise MultiViewAdmissionError("Image bytes or size invalid")
    if image.mime_type == "image/png" and data[:8] != b"\x89PNG\r\n\x1a\n":
        raise MultiViewAdmissionError("Invalid PNG header")
    if image.mime_type == "image/jpeg" and data[:3] != b"\xff\xd8\xff":
        raise MultiViewAdmissionError("Invalid JPEG header")
    try:
        with Image.open(io.BytesIO(data)) as pic:
            expected = "PNG" if image.mime_type == "image/png" else "JPEG"
            if pic.format != expected or min(pic.size) < 128 or max(pic.size) > 8192 or pic.width * pic.height > 30_000_000:
                raise MultiViewAdmissionError("Invalid image format/dimensions")
            pic.verify()
    except (OSError, UnidentifiedImageError, ValueError) as error:
        raise MultiViewAdmissionError("Image decode failed") from error
    return hashlib.sha256(data).hexdigest()


def prepare_meshy(images: list[PrivateImage], *, model: str = MODEL,
                  geometry_resolution: str = "2k", texture_resolution: str = "8k") -> PreparedMultiView:
    if model != MODEL or geometry_resolution != "2k" or texture_resolution != "8k":
        raise MultiViewAdmissionError("Only approved Meshy 7.1 Ultra 2k / 8k textures supported")
    if type(images) is not list or not 2 <= len(images) <= 4:
        raise MultiViewAdmissionError("2-4 distinct images required")
    views = tuple(image.view for image in images)
    if views[0] != "front" or len(set(views)) != len(views) or any(v not in ("front","three_quarter","left","right","back") for v in views):
        raise MultiViewAdmissionError("Front-first unique viewpoints required")
    if sum(len(image.content) for image in images) > MAX_TOTAL_BYTES:
        raise MultiViewAdmissionError("Total image bytes limit")
    hashes = tuple(_digest_valid_image(image) for image in images)
    if len(set(hashes)) != len(hashes):
        raise MultiViewAdmissionError("Duplicate image contents")
    return PreparedMultiView("meshy", ENDPOINT, model, len(images), hashes, views,
                             geometry_resolution, texture_resolution, ESTIMATED_CREDITS)


def build_meshy_payload(prepared: PreparedMultiView, images: list[PrivateImage]) -> dict:
    """Data-URI payload only. Does not send, upload, log, bill or expose any asset."""
    if prepared.status != "DRY_RUN_UNBILLED" or prepared != prepare_meshy(
        images, model=prepared.model, geometry_resolution=prepared.geometry_resolution,
        texture_resolution=prepared.texture_resolution):
        raise MultiViewAdmissionError("Images or admission changed")
    urls = [f"data:{im.mime_type};base64,{base64.b64encode(im.content).decode('ascii')}" for im in images]
    return {"image_urls": urls, "texture_image_urls": urls, "should_remesh": False, "ai_model": MODEL, "geometry_resolution": "2k",
            "texture_resolution": "8k", "should_texture": True, "enable_pbr": True,
            "image_enhancement": False, "remove_lighting": True,
            "multi_view_thumbnails": True, "target_formats": ["glb","obj","fbx","3mf"]}
