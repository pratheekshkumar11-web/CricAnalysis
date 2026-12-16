"""Security validation for uploaded cricket files and ZIP archives."""

import hashlib
import io
import re
import zipfile
from pathlib import Path

from fastapi import UploadFile

from app.core.exceptions import AppError

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".json", ".zip"}
INNER_ARCHIVE_EXTENSIONS = {".csv", ".xlsx", ".json"}

# Dangerous executable / binary signatures that must never pass as cricket datasets.
FORBIDDEN_MAGIC_PREFIXES = (
    b"MZ",  # Windows PE/EXE/DLL
    b"\x7fELF",  # Linux ELF
    b"\xfe\xed\xfa",  # Mach-O
    b"\xcf\xfa\xed\xfe",  # Mach-O 64
    b"#!/",  # Unix script shebang
    b"#!",  # Script shebang
)

ZIP_MAGIC = b"PK\x03\x04"
ZIP_EMPTY_MAGIC = b"PK\x05\x06"


def sanitize_filename(raw_name: str) -> str:
    """Strip directory components and unsafe characters to prevent path traversal."""
    base = Path(raw_name.replace("\\", "/")).name
    base = base.replace("\x00", "").strip()
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    cleaned = cleaned.lstrip(".")
    if not cleaned:
        cleaned = "uploaded_dataset"
    return cleaned[:160]


def safe_resolve_under(root_dir: Path, target_path: Path) -> Path:
    """Verify target_path stays strictly inside root_dir after resolution."""
    resolved_root = root_dir.resolve()
    resolved_target = target_path.resolve()
    if not resolved_target.is_relative_to(resolved_root):
        raise AppError(
            "Invalid storage path detected (path traversal blocked).",
            code="PATH_TRAVERSAL_BLOCKED",
            status_code=400,
        )
    return resolved_target


def compute_sha256(payload: bytes) -> str:
    """Return SHA-256 hex digest of immutable raw bytes."""
    return hashlib.sha256(payload).hexdigest()


def inspect_content_magic(filename: str, payload: bytes) -> str:
    """Validate file content magic bytes / structure rather than trusting file extension alone."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise AppError(
            f"Unsupported file extension '{ext}'. Allowed: CSV, XLSX, JSON, ZIP.",
            code="UNSUPPORTED_FILE_TYPE",
            status_code=400,
        )

    if len(payload) == 0:
        raise AppError(
            f"Uploaded file '{filename}' is empty.",
            code="EMPTY_FILE",
            status_code=400,
        )

    for magic in FORBIDDEN_MAGIC_PREFIXES:
        if payload.startswith(magic):
            raise AppError(
                f"Suspicious executable signature detected in '{filename}'. File quarantined.",
                code="SUSPICIOUS_FILE_CONTENT",
                status_code=400,
            )

    if ext in {".xlsx", ".zip"}:
        if not (payload.startswith(ZIP_MAGIC) or payload.startswith(ZIP_EMPTY_MAGIC)):
            raise AppError(
                f"File '{filename}' does not match ZIP/XLSX container signature.",
                code="INVALID_FILE_SIGNATURE",
                status_code=400,
            )
        if ext == ".xlsx":
            try:
                with zipfile.ZipFile(io.BytesIO(payload)) as zf:
                    names = set(zf.namelist())
                    if "[Content_Types].xml" not in names:
                        raise AppError(
                            f"File '{filename}' is not a valid OOXML Excel (.xlsx) workbook.",
                            code="INVALID_XLSX_STRUCTURE",
                            status_code=400,
                        )
            except zipfile.BadZipFile as exc:
                raise AppError(
                    f"Corrupted XLSX container in '{filename}'.",
                    code="CORRUPT_XLSX",
                    status_code=400,
                ) from exc
            return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        return "application/zip"

    # Text-based formats (.csv, .json): forbid NUL bytes and verify text decoding.
    if b"\x00" in payload[:8192]:
        raise AppError(
            f"Binary NUL bytes found in text file '{filename}'.",
            code="BINARY_IN_TEXT_FILE",
            status_code=400,
        )

    try:
        sample_text = payload[:65536].decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            sample_text = payload[:65536].decode("latin-1")
        except UnicodeDecodeError as exc:
            raise AppError(
                f"Unable to decode '{filename}' as text.",
                code="UNREADABLE_TEXT",
                status_code=400,
            ) from exc

    stripped = sample_text.lstrip()
    if stripped.lower().startswith("<!doctype html") or stripped.lower().startswith("<script"):
        raise AppError(
            f"HTML/script payload disguised as '{filename}' was blocked.",
            code="SUSPICIOUS_HTML_PAYLOAD",
            status_code=400,
        )

    if ext == ".json":
        if not (stripped.startswith("{") or stripped.startswith("[")):
            raise AppError(
                f"File '{filename}' does not start with valid JSON object/array syntax.",
                code="INVALID_JSON_SYNTAX",
                status_code=400,
            )
        return "application/json"

    return "text/csv"


def extract_supported_from_zip(
    archive_name: str,
    payload: bytes,
    max_uncompressed_bytes: int,
    max_files: int,
) -> list[tuple[str, bytes, str]]:
    """Safely inspect and extract supported CSV/XLSX/JSON entries from a ZIP archive."""
    extracted: list[tuple[str, bytes, str]] = []
    total_uncompressed = 0

    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as zf:
            infos = [info for info in zf.infolist() if not info.is_dir()]
            if not infos:
                raise AppError(
                    f"ZIP archive '{archive_name}' contains no files.",
                    code="EMPTY_ARCHIVE",
                    status_code=400,
                )

            for info in infos:
                member_name = info.filename.replace("\\", "/")
                if member_name.startswith("/") or ".." in Path(member_name).parts or ":" in member_name:
                    raise AppError(
                        f"Blocked path traversal entry '{info.filename}' inside '{archive_name}'.",
                        code="ARCHIVE_PATH_TRAVERSAL",
                        status_code=400,
                    )

                # Reject Unix symlinks stored in ZIP external attributes (0120000).
                if ((info.external_attr >> 16) & 0o170000) == 0o120000:
                    raise AppError(
                        f"Blocked symlink entry '{info.filename}' inside '{archive_name}'.",
                        code="ARCHIVE_SYMLINK_BLOCKED",
                        status_code=400,
                    )

                ext = Path(member_name).suffix.lower()
                if ext not in INNER_ARCHIVE_EXTENSIONS:
                    continue

                if info.file_size < 0:
                    continue

                total_uncompressed += info.file_size
                if total_uncompressed > max_uncompressed_bytes:
                    raise AppError(
                        f"ZIP archive '{archive_name}' exceeds uncompressed size limit.",
                        code="ARCHIVE_SIZE_LIMIT",
                        status_code=400,
                    )

                if info.compress_size > 0 and (info.file_size / info.compress_size) > 100:
                    raise AppError(
                        f"Suspicious compression ratio detected in '{info.filename}'.",
                        code="SUSPICIOUS_ZIP_RATIO",
                        status_code=400,
                    )

                if len(extracted) >= max_files:
                    raise AppError(
                        f"Archive '{archive_name}' exceeds maximum {max_files} supported files per batch.",
                        code="BATCH_FILE_LIMIT",
                        status_code=400,
                    )

                with zf.open(info, "r") as member_fp:
                    member_bytes = member_fp.read(max_uncompressed_bytes + 1)
                if len(member_bytes) > max_uncompressed_bytes:
                    raise AppError(
                        f"Extracted entry '{info.filename}' exceeds size limit.",
                        code="ARCHIVE_SIZE_LIMIT",
                        status_code=400,
                    )

                mime = inspect_content_magic(member_name, member_bytes)
                safe_name = sanitize_filename(member_name)
                extracted.append((safe_name, member_bytes, mime))
    except zipfile.BadZipFile as exc:
        raise AppError(
            f"Corrupted ZIP archive '{archive_name}'.",
            code="CORRUPT_ZIP",
            status_code=400,
        ) from exc

    if not extracted:
        raise AppError(
            f"ZIP archive '{archive_name}' contained no supported CSV, XLSX, or JSON files.",
            code="NO_SUPPORTED_ARCHIVE_FILES",
            status_code=400,
        )
    return extracted


async def read_upload_bounded(upload: UploadFile, max_bytes: int) -> bytes:
    """Read an UploadFile up to max_bytes + 1 to enforce strict size limits without OOM."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise AppError(
                f"File '{upload.filename}' exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB).",
                code="FILE_TOO_LARGE",
                status_code=413,
            )
        chunks.append(chunk)
    return b"".join(chunks)
