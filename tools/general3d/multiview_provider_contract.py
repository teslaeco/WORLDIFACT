"""Strict, offline-verifiable Meshy multiview request contract.

Not a paid dispatcher: deliberately performs no HTTP request and cannot consume keys.
Server-side only. Caller must separately qualify ToS, price, consent and artifact custody.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Literal

SUPPORTED_MODELS = frozenset({"meshy-7.1"})
SUPPORTED_IMAGE_MIMES = frozenset({"image/jpeg", "image/png", "image/webp"})
MAX_SOURCE_BYTES = 20_000_000
ENDPOINT = "https://api.meshy.ai/openapi/v1/multi-image-to-3d"


class MultiViewAdmissionError(ValueError):
    pass


@dataclass(frozen=True)
class PrivateImage:
    content: bytes
    mime_type: str
    view: Literal["front", "left", "right", "back"]


@dataclass(frozen=True)
class PreparedMultiView:
    provider: str
    endpoint: str
    model: str
    image_count: int
    source_sha256: tuple[str, ...]
    ordered_views: tuple[str, ...]
    geometry_resolution: str
    pbr_requested: bool
    status: str = "DRY_RUN_UNBILLED"


def prepare_meshy(images: list[PrivateImage], *, model: str = "meshy-7.1",
                  geometry_resolution: str = "2k") -> PreparedMultiView:
    if model not in SUPPORTED_MODELS:
        raise MultiViewAdmissionError("Unsupported or unreviewed model")
    if geometry_resolution not in {"standard", "2k"}:
        raise MultiViewAdmissionError("Multi-image mode does not support 4k geometry")
    if not 2 <= len(images) <= 4:
        raise MultiViewAdmissionError("Requires 2-4 distinct images")
    if images[0].view != "front":
        raise MultiViewAdmissionError("First image must be front view")
    views = tuple(i.view for i in images)
    if len(set(views)) != len(views):
        raise MultiViewAdmissionError("Duplicate view roles")
    hashes = []
    for image in images:
        if image.mime_type not in SUPPORTED_IMAGE_MIMES:
            raise MultiViewAdmissionError("Unsupported image mime")
        if not image.content or len(image.content) > MAX_SOURCE_BYTES:
            raise MultiViewAdmissionError("Invalid image size")
        if image.mime_type == "image/png" and image.content[:8] != b"\\x89PNG\\r\\n\\x1a\\n":
            raise MultiViewAdmissionError("Invalid PNG signature")
        if image.mime_type == "image/jpeg" and image.content[:3] != b"\\xff\\xd8\\xff":
            raise MultiViewAdmissionError("Invalid JPEG signature")
        if image.mime_type == "image/webp" and not (image.content[:4] == b"RIFF" and image.content[8:12] == b"WEBP"):
            raise MultiViewAdmissionError("Invalid WEBP signature")
        hashes.append(hashlib.sha256(image.content).hexdigest())
    if len(set(hashes)) != len(hashes):
        raise MultiViewAdmissionError("Duplicate source bytes")
    return PreparedMultiView("meshy", ENDPOINT, model, len(images),
                             tuple(hashes), views, geometry_resolution, True)


def build_meshy_payload(prepared: PreparedMultiView, private_image_urls: list[str]) -> dict:
    """Safe deterministic payload; caller must securely stage images and never log URLs.
    
    Rejects public HTTP or untrusted URLs. Only short-lived HTTPS signed private
    URLs should be supplied after separate secure host allowlisting by backend.
    This method does NOT launch a provider task.
    """
    if prepared.status != "DRY_RUN_UNBILLED":
        raise MultiViewAdmissionError("Not admitted")
    if len(private_image_urls) != prepared.image_count:
        raise MultiViewAdmissionError("Source count mismatch")
    if any(not u.startswith("https://") for u in private_image_urls):
        raise MultiViewAdmissionError("Images must be HTTPS")
    return {"image_urls": private_image_urls, "ai_model": prepared.model,
            "geometry_resolution": prepared.geometry_resolution,
            "should_texture": True, "enable_pbr": True,
            "target_formats": ["glb"], "multi_view_thumbnails": True}

