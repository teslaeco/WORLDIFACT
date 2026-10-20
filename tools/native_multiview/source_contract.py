"""WORLDIFACT Native Multi-View input contract (no SaaS, no GPU, no billing).

Never confuse generated 2D views with calibrated photography.
Source and foreground masks must both be cryptographically verified.
A mesh or 8K claim is impossible at this admission stage.
"""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import io
import json
import re
import zipfile
from PIL import Image

VIEWS = ("front", "three_quarter", "right", "back")
MODEL = "facebook/map-anything-apache"
MODEL_LICENSE = "Apache-2.0"
SHA256 = re.compile(r"[a-f0-9]{64}")
MAX_ARCHIVE = 24_000_000
MAX_UNCOMPRESSED = 48_000_000


class Refused(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise Refused(reason)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class ImageRecord:
    view: str
    name: str
    sha256: str
    width: int
    height: int
    pixels: bytes


@dataclass(frozen=True)
class SourceReceipt:
    archive_sha256: str
    model_id: str
    model_license: str
    views: tuple[ImageRecord, ...]
    source_kind: str = "GENERATED_SYNTHETIC_UNCALIBRATED"
    stage: str = "SOURCE_VERIFIED_NO_GPU"
    texture_8k_ready: bool = False
    print_ready: bool = False


def _zip_open(raw: bytes):
    require(type(raw) is bytes and 500 <= len(raw) <= MAX_ARCHIVE, "ARCHIVE_BYTES_INVALID")
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
        infos = z.infolist()
        names = [p.filename for p in infos]
        require(5 <= len(names) <= 8 and len(set(names)) == len(names), "ARCHIVE_ENTRY_COUNT_INVALID")
        require(all(not i.is_dir() and "/" not in i.filename and "\\" not in i.filename
                    and not i.filename.startswith(".") and not i.flag_bits & 1
                    for i in infos), "ARCHIVE_PATH_OR_ENCRYPTION_REFUSED")
        require(sum(i.file_size for i in infos) <= MAX_UNCOMPRESSED, "ARCHIVE_EXPANSION_REFUSED")
        require(z.testzip() is None, "ARCHIVE_CRC_FAILED")
        return z
    except (OSError, zipfile.BadZipFile, zipfile.LargeZipFile):
        raise Refused("ARCHIVE_INVALID") from None


def _png(data: bytes):
    require(100 <= len(data) <= 15_000_000 and
            data[:8] == b"\x89PNG\r\n\x1a\n", "PNG_BYTES_INVALID")
    try:
        with Image.open(io.BytesIO(data)) as img:
            require(img.format == "PNG" and img.mode in ("RGB", "RGBA")
                    and min(img.size) >= 256 and max(img.size) <= 4096
                    and img.width * img.height <= 16_000_000,
                    "PNG_FORMAT_OR_DIMENSIONS_INVALID")
            size = img.size
            img.verify()
            return size
    except (OSError, ValueError):
        raise Refused("PNG_DECODE_FAILED") from None


def prepare_archive(raw: bytes, *, expected_sha256: str) -> SourceReceipt:
    require(isinstance(expected_sha256, str) and SHA256.fullmatch(expected_sha256),
            "EXPECTED_SOURCE_HASH_MISSING")
    require(digest(raw) == expected_sha256, "SOURCE_HASH_MISMATCH")
    z = _zip_open(raw)
    try:
        manifest = json.loads(z.read("manifest.json"))
        require(type(manifest) is dict and manifest.get("project") == "WORLDIFACT"
                and manifest.get("variant") == "RAPPER_MULTI_VIEW",
                "WRONG_SOURCE_PROJECT")
        entries = manifest.get("views")
        require(type(entries) is list and len(entries) == 4, "FOUR_VIEW_MANIFEST_REQUIRED")
        by_view = {e.get("view"): e for e in entries if type(e) is dict}
        require(len(by_view) == 4 and set(by_view) == set(VIEWS), "FOUR_DISTINCT_VIEW_ROLES_REQUIRED")
        accepted = []
        for view in VIEWS:
            name = view + ".png"
            entry = by_view[view]
            require(entry.get("name") == name and name in z.namelist(),
                    "VIEW_FILE_MISSING")
            data = z.read(name)
            require(entry.get("sha256") == digest(data), "VIEW_HASH_MISMATCH")
            w, h = _png(data)
            require(entry.get("width") == w and entry.get("height") == h,
                    "VIEW_IMAGE_DIMENSIONS_MISMATCH")
            accepted.append(ImageRecord(view, name, digest(data), w, h, data))
        require(len(set(x.sha256 for x in accepted)) == 4, "DUPLICATE_VIEW_BYTES")
        return SourceReceipt(expected_sha256, MODEL, MODEL_LICENSE, tuple(accepted))
    except (KeyError, TypeError, ValueError, json.JSONDecodeError, zipfile.BadZipFile) as error:
        if isinstance(error, Refused):
            raise
        raise Refused("SOURCE_MANIFEST_INVALID") from None
    finally:
        z.close()


def prepare_mask_bundle(source: SourceReceipt, raw: bytes) -> tuple[ImageRecord, ...]:
    """Separate reviewed four-view masks; NEVER infer from a text prompt."""
    z = _zip_open(raw)
    try:
        manifest = json.loads(z.read("manifest.json"))
        require(type(manifest) is dict and manifest.get("project") == "WORLDIFACT"
                and manifest.get("sourceSha256") == source.archive_sha256
                and manifest.get("reviewedForeground") is True,
                "MASKS_NOT_BOUND_OR_NOT_REVIEWED")
        records = manifest.get("masks")
        require(type(records) is list and len(records) == 4, "FOUR_MASKS_REQUIRED")
        by_view = {r.get("view"): r for r in records if type(r) is dict}
        require(set(by_view) == set(VIEWS), "FOUR_MASK_ROLES_REQUIRED")
        out = []
        for image in source.views:
            name = image.view + "_mask.png"
            require(by_view[image.view].get("name") == name and name in z.namelist(),
                    "MASK_FILE_MISSING")
            data = z.read(name)
            require(by_view[image.view].get("sha256") == digest(data), "MASK_HASH_MISMATCH")
            try:
                with Image.open(io.BytesIO(data)) as mask:
                    require(mask.format == "PNG" and mask.size == (image.width,image.height),
                            "MASK_DIMENSIONS_OR_FORMAT_INVALID")
                    mask = mask.convert("L")
                    coverage = sum(mask.histogram()[200:]) / (mask.width * mask.height)
                    require(.02 < coverage < .95, "MASK_EMPTY_OR_FULL")
                    require(mask.getextrema()[0] < 50 and mask.getextrema()[1] > 205,
                            "BINARY_FOREGROUND_REQUIRED")
            except OSError:
                raise Refused("MASK_DECODE_FAILED") from None
            out.append(ImageRecord(image.view, name, digest(data), image.width,image.height,data))
        return tuple(out)
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        if isinstance(error, Refused):
            raise
        raise Refused("MASK_MANIFEST_INVALID") from None
    finally:
        z.close()
