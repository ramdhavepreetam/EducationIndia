"""
Local filesystem provider — dev/self-hosted environments.
Files saved under backend/uploads/{folder}/{filename}.
Served via FastAPI StaticFiles mount at /static.
"""

import os
import re
import uuid

import aiofiles

from app.config import settings
from app.modules.media.providers.base import MediaProvider
from app.shared.exceptions import BadRequest

# Uploads directory relative to backend/ root
_UPLOADS_DIR = os.path.realpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "uploads")
)
_SAFE_SEGMENT_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_path_component(value: str, fallback: str) -> str:
    base = os.path.basename(value.replace("\\", "/")).strip()
    cleaned = _SAFE_SEGMENT_RE.sub("_", base).strip("._")
    return cleaned or fallback


def _resolve_within_uploads(*parts: str) -> str:
    candidate = os.path.realpath(os.path.join(_UPLOADS_DIR, *parts))
    if candidate != _UPLOADS_DIR and not candidate.startswith(_UPLOADS_DIR + os.sep):
        raise BadRequest("Invalid storage path")
    return candidate


class LocalProvider(MediaProvider):

    async def upload(
        self,
        file_bytes: bytes,
        filename: str,
        folder: str,
        content_type: str = "image/jpeg",
    ) -> tuple[str, str]:
        """Save file to uploads/{folder}/{uuid}_{filename}. Returns (storage_key, url)."""
        safe_folder = _safe_path_component(folder, "misc")
        safe_name = _safe_path_component(filename, "upload.bin")
        unique_name = f"{uuid.uuid4().hex}_{safe_name}"

        folder_path = _resolve_within_uploads(safe_folder)
        os.makedirs(folder_path, exist_ok=True)

        file_path = _resolve_within_uploads(safe_folder, unique_name)
        async with aiofiles.open(file_path, "wb") as f:
            await f.write(file_bytes)

        # storage_key = relative path from uploads root
        storage_key = f"{safe_folder}/{unique_name}"
        # Public URL via /static mount
        base_url = getattr(settings, "BASE_URL", "http://localhost:8000")
        public_url = f"{base_url}/static/{storage_key}"
        return storage_key, public_url

    async def delete(self, storage_key: str) -> bool:
        """Remove file from filesystem. Returns True if deleted, False if not found."""
        file_path = _resolve_within_uploads(storage_key)
        if os.path.isfile(file_path):
            os.remove(file_path)
            return True
        return False
