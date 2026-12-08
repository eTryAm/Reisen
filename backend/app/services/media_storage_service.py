"""
Pluggable Media & Document Storage Service for Reisen Rent a Car.

Never stores large image/PDF binaries in PostgreSQL. Stores object metadata + keys only:
- Local persistent disk backend (`settings.UPLOAD_DIR/rentals/...`) with strict traversal checks
- Optional Supabase Storage REST backend when `SUPABASE_URL` & `SUPABASE_SERVICE_ROLE_KEY` are set

Uses Pillow for image validation, EXIF auto-orientation, metadata stripping, resizing,
and thumbnail generation.
"""

from dataclasses import dataclass
import hashlib
import io
from pathlib import Path
from typing import Literal, Optional
import uuid

from fastapi import HTTPException, status
import httpx
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings

settings = get_settings()

ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_DOC_MIMES = {"image/jpeg", "image/png", "image/webp", "application/pdf"}
MIME_ALIASES = {
    "image/jpg": "image/jpeg",
    "image/pjpeg": "image/jpeg",
    "image/x-png": "image/png",
}
EXT_BY_MIME = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}


@dataclass(frozen=True)
class StoredMediaAsset:
    storage_backend: str
    storage_key: str
    thumb_storage_key: Optional[str]
    mime_type: str
    file_size_bytes: int
    width: Optional[int]
    height: Optional[int]
    sha256_hash: str


def detect_magic_mime(content: bytes) -> Optional[str]:
    if not content:
        return None
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"RIFF") and len(content) >= 12 and content[8:12] == b"WEBP":
        return "image/webp"
    if b"%PDF-" in content[:1024]:
        return "application/pdf"
    return None


def _resolve_backend() -> Literal["local", "supabase"]:
    configured = (settings.MEDIA_STORAGE_BACKEND or "auto").strip().lower()
    has_supabase = bool(
        (settings.SUPABASE_URL or "").strip() and (settings.SUPABASE_SERVICE_ROLE_KEY or "").strip()
    )
    if configured == "supabase":
        if not has_supabase:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase storage backend selected but SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY are missing.",
            )
        return "supabase"
    if configured == "auto" and has_supabase:
        return "supabase"
    return "local"


def _local_root() -> Path:
    root = (Path(settings.UPLOAD_DIR) / "rentals").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_local_path(storage_key: str) -> Path:
    clean_key = storage_key.lstrip("/").replace("..", "")
    root = _local_root()
    target = (root / clean_key).resolve()
    if not target.is_relative_to(root):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid media storage path")
    return target


def _supabase_bucket(bucket_kind: Literal["media", "docs"]) -> str:
    return (
        settings.SUPABASE_RENTAL_MEDIA_BUCKET
        if bucket_kind == "media"
        else settings.SUPABASE_PROVIDER_DOCS_BUCKET
    )


async def _put_object(
    backend: str,
    bucket_kind: Literal["media", "docs"],
    storage_key: str,
    data: bytes,
    mime_type: str,
) -> None:
    if backend == "local":
        dest = _safe_local_path(storage_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return

    bucket = _supabase_bucket(bucket_kind)
    base_url = settings.SUPABASE_URL.rstrip("/")
    url = f"{base_url}/storage/v1/object/{bucket}/{storage_key.lstrip('/')}"
    headers = {
        "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
        "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
        "Content-Type": mime_type,
        "x-upsert": "true",
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(url, headers=headers, content=data)
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Object storage upload failed",
            )


async def read_object_bytes(
    storage_backend: str,
    storage_key: str,
    bucket_kind: Literal["media", "docs"],
) -> Optional[bytes]:
    if storage_backend == "local":
        path = _safe_local_path(storage_key)
        if not path.is_file():
            return None
        return path.read_bytes()

    if storage_backend == "supabase":
        if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
            return None
        bucket = _supabase_bucket(bucket_kind)
        base_url = settings.SUPABASE_URL.rstrip("/")
        url = f"{base_url}/storage/v1/object/authenticated/{bucket}/{storage_key.lstrip('/')}"
        headers = {
            "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code == 200:
                return resp.content
    return None


async def delete_object(
    storage_backend: str,
    storage_key: Optional[str],
    bucket_kind: Literal["media", "docs"],
) -> None:
    if not storage_key:
        return
    if storage_backend == "local":
        try:
            path = _safe_local_path(storage_key)
            if path.is_file():
                path.unlink()
        except Exception:
            pass
        return

    if storage_backend == "supabase" and settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY:
        bucket = _supabase_bucket(bucket_kind)
        base_url = settings.SUPABASE_URL.rstrip("/")
        url = f"{base_url}/storage/v1/object/{bucket}/{storage_key.lstrip('/')}"
        headers = {
            "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                await client.delete(url, headers=headers)
        except Exception:
            pass


def _process_image_variants(
    raw_bytes: bytes,
    max_width: int = 1600,
    thumb_width: int = 640,
) -> tuple[bytes, bytes, str, int, int]:
    """Validate, EXIF-orient, strip EXIF metadata, and produce display + thumbnail bytes."""
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.load()
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "LA", "P"):
                img_rgb = img.convert("RGB")
            else:
                img_rgb = img.convert("RGB")

            disp = img_rgb.copy()
            disp.thumbnail((max_width, max_width), Image.Resampling.LANCZOS)
            width, height = disp.size

            disp_buf = io.BytesIO()
            disp.save(disp_buf, format="WEBP", quality=84, method=4)
            disp_bytes = disp_buf.getvalue()

            thumb = img_rgb.copy()
            thumb.thumbnail((thumb_width, thumb_width), Image.Resampling.LANCZOS)
            thumb_buf = io.BytesIO()
            thumb.save(thumb_buf, format="WEBP", quality=78, method=4)
            thumb_bytes = thumb_buf.getvalue()

            return disp_bytes, thumb_bytes, "image/webp", width, height
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is not a valid readable image (JPG, PNG, or WEBP).",
        ) from exc


async def store_rental_image(
    *,
    content: bytes,
    declared_mime: Optional[str],
    prefix: str,
    max_size_mb: Optional[int] = None,
) -> StoredMediaAsset:
    """Validate and store a vehicle gallery image or provider logo with thumbnail."""
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty")

    limit_mb = max_size_mb or settings.MAX_FILE_SIZE_MB
    if len(content) > limit_mb * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image exceeds max size of {limit_mb}MB",
        )

    detected = detect_magic_mime(content)
    norm_declared = MIME_ALIASES.get((declared_mime or "").lower().split(";")[0].strip(), (declared_mime or "").lower().split(";")[0].strip())
    effective_mime = detected or norm_declared
    if effective_mime not in ALLOWED_IMAGE_MIMES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image format. Only JPG, PNG, and WEBP images are allowed.",
        )

    disp_bytes, thumb_bytes, out_mime, width, height = _process_image_variants(content)
    backend = _resolve_backend()
    asset_uuid = uuid.uuid4().hex
    clean_prefix = prefix.strip("/")
    storage_key = f"{clean_prefix}/{asset_uuid}.webp"
    thumb_key = f"{clean_prefix}/{asset_uuid}_thumb.webp"

    await _put_object(backend, "media", storage_key, disp_bytes, out_mime)
    await _put_object(backend, "media", thumb_key, thumb_bytes, out_mime)

    return StoredMediaAsset(
        storage_backend=backend,
        storage_key=storage_key,
        thumb_storage_key=thumb_key,
        mime_type=out_mime,
        file_size_bytes=len(disp_bytes),
        width=width,
        height=height,
        sha256_hash=hashlib.sha256(disp_bytes).hexdigest(),
    )


async def store_provider_document(
    *,
    content: bytes,
    declared_mime: Optional[str],
    filename: str,
    prefix: str,
    max_size_mb: Optional[int] = None,
) -> StoredMediaAsset:
    """Validate and store a private provider KYC/business document (PDF, JPG, PNG, WEBP)."""
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded document is empty")

    limit_mb = max_size_mb or settings.MAX_FILE_SIZE_MB
    if len(content) > limit_mb * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Document exceeds max size of {limit_mb}MB",
        )

    detected = detect_magic_mime(content)
    norm_declared = MIME_ALIASES.get((declared_mime or "").lower().split(";")[0].strip(), (declared_mime or "").lower().split(";")[0].strip())
    effective_mime = detected or norm_declared

    if effective_mime not in ALLOWED_DOC_MIMES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported document type. Allowed formats: PDF, JPG, PNG, WEBP.",
        )
    if settings.is_production and detected is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File bytes do not match a valid PDF, JPG, PNG, or WEBP signature.",
        )

    width: Optional[int] = None
    height: Optional[int] = None
    stored_bytes = content
    if effective_mime in ALLOWED_IMAGE_MIMES:
        stored_bytes, _, effective_mime, width, height = _process_image_variants(
            content, max_width=2200, thumb_width=640
        )

    ext = EXT_BY_MIME.get(effective_mime, ".bin")
    backend = _resolve_backend()
    clean_prefix = prefix.strip("/")
    storage_key = f"{clean_prefix}/{uuid.uuid4().hex}{ext}"

    await _put_object(backend, "docs", storage_key, stored_bytes, effective_mime)

    return StoredMediaAsset(
        storage_backend=backend,
        storage_key=storage_key,
        thumb_storage_key=None,
        mime_type=effective_mime,
        file_size_bytes=len(stored_bytes),
        width=width,
        height=height,
        sha256_hash=hashlib.sha256(stored_bytes).hexdigest(),
    )
