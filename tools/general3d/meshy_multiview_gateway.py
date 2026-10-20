"""Authenticated Meshy 7.1 gateway. No implicit POST, retries or public uploads.

Only instantiate on a trusted backend runner. Credentials must come from secrets.
Provider task URLs are not printed. No GPU/RunPod operations occur here.
"""
from __future__ import annotations
import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

API = "https://api.meshy.ai"
PATH = "/openapi/v1/multi-image-to-3d"
TASK_ID = re.compile(r"[A-Za-z0-9_-]{10,100}")
MAX_JSON = 512 * 1024
MAX_BINARY = 256 * 1024 * 1024


class MeshyError(RuntimeError):
    """Sanitized failure reason; never print provider error bodies or input URLs."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


class MeshyGateway:
    def __init__(self, api_key: str, *, opener=None):
        if not isinstance(api_key, str) or len(api_key) < 12:
            raise MeshyError("MESHY_API_KEY_MISSING")
        self._key = api_key
        self._opener = opener if opener is not None else urllib.request.build_opener(NoRedirect)
        self._submitted = False

    def _json(self, method: str, path: str, payload: dict | None = None) -> dict:
        if method not in ("GET", "POST"):
            raise MeshyError("HTTP_METHOD_NOT_ALLOWED")
        if not (path in ("/openapi/v1/balance", PATH) or
                path.startswith(PATH + "/") and TASK_ID.fullmatch(path[len(PATH)+1:])):
            raise MeshyError("PROVIDER_ROUTE_NOT_ALLOWLISTED")
        body = None if payload is None else json.dumps(payload, separators=(",", ":")).encode("utf-8")
        request = urllib.request.Request(
            API + path, data=body, method=method,
            headers={"Authorization": "Bearer " + self._key,
                     "Accept": "application/json",
                     "Content-Type": "application/json"}
        )
        try:
            with self._opener.open(request, timeout=30) as response:
                raw = response.read(MAX_JSON + 1)
        except urllib.error.HTTPError as error:
            if error.code == 402:
                raise MeshyError("MESHY_INSUFFICIENT_CREDITS") from None
            if error.code == 401:
                raise MeshyError("MESHY_AUTHENTICATION_FAILED") from None
            if error.code == 429:
                raise MeshyError("MESHY_RATE_LIMITED") from None
            raise MeshyError("MESHY_PROVIDER_HTTP_FAILURE") from None
        except Exception:
            raise MeshyError("MESHY_PROVIDER_UNKNOWN_NO_PAID_RETRY") from None
        if len(raw) > MAX_JSON:
            raise MeshyError("MESHY_JSON_OVERSIZED")
        try:
            output = json.loads(raw)
        except (UnicodeError, ValueError):
            raise MeshyError("MESHY_INVALID_JSON") from None
        if type(output) is not dict:
            raise MeshyError("MESHY_INVALID_RESPONSE")
        return output

    def balance(self) -> int:
        value = self._json("GET", "/openapi/v1/balance").get("balance")
        if type(value) is not int or value < 0:
            raise MeshyError("MESHY_BALANCE_UNKNOWN")
        return value

    def submit_once(self, payload: dict) -> str:
        if self._submitted:
            raise MeshyError("PAID_SUBMISSION_ALREADY_ATTEMPTED")
        if payload.get("ai_model") != "meshy-7.1" or payload.get("texture_resolution") != "8k" or payload.get("geometry_resolution") != "2k":
            raise MeshyError("UNAPPROVED_PAID_GENERATION_SETTINGS")
        self._submitted = True  # set BEFORE HTTP so ambiguous ACK cannot trigger retry
        result = self._json("POST", PATH, payload).get("result")
        if not isinstance(result, str) or not TASK_ID.fullmatch(result):
            raise MeshyError("SUBMITTED_TASK_ID_UNKNOWN_MANUAL_RECONCILIATION")
        return result

    def task(self, task_id: str) -> dict:
        if not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id):
            raise MeshyError("INVALID_MESHY_TASK_ID")
        result = self._json("GET", PATH + "/" + task_id)
        if result.get("id") != task_id or result.get("status") not in ("PENDING", "IN_PROGRESS", "SUCCEEDED", "FAILED", "CANCELED"):
            raise MeshyError("MESHY_TASK_STATE_UNTRUSTED")
        return result

    def download_to(self, url: str, path: Path, *, max_bytes: int = MAX_BINARY) -> int:
        parsed = urlsplit(url) if isinstance(url, str) else None
        if parsed is None or parsed.scheme != "https" or parsed.hostname != "assets.meshy.ai" or parsed.username or parsed.password or parsed.port or parsed.fragment:
            raise MeshyError("UNTRUSTED_ASSET_HOST")
        if path.exists() or path.is_symlink():
            raise MeshyError("OUTPUT_ALREADY_EXISTS")
        try:
            with self._opener.open(urllib.request.Request(url, method="GET"), timeout=45) as r, path.open("xb") as out:
                total = 0
                while True:
                    part = r.read(1024 * 1024)
                    if not part:
                        break
                    total += len(part)
                    if total > max_bytes:
                        raise MeshyError("ASSET_EXCEEDS_SIZE_LIMIT")
                    out.write(part)
        except MeshyError:
            raise
        except Exception:
            raise MeshyError("ASSET_READ_FAILURE_NO_DUPLICATE_SUBMISSION") from None
        if total < 28:
            raise MeshyError("ASSET_EMPTY")
        return total
