"""Locations shared by acquisition, training and independent verification."""
import os
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("EARTH_TRAIN_ROOT", SOURCE_ROOT))
PARENT_32B = "r9-width32-init-20261120"


def archive_root():
    return Path(os.environ["WORLDIFACT_ARCHIVE"])


def index_for_verification(size):
    if size == 16:
        return ROOT / "init16" / "weights-index.json"
    if size != 32:
        raise ValueError(f"Unsupported model size: {size}")
    # Offline evidence bundles may include a copy of the index beside their results.
    archive = archive_root() if "WORLDIFACT_ARCHIVE" in os.environ else ROOT / "reports"
    return archive / PARENT_32B / "weights-index.json"
