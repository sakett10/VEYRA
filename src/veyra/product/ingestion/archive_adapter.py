"""Safe archive extraction (.zip, .tar, .tar.gz, .gz) with path-traversal and bomb protection."""

from __future__ import annotations

import gzip
import io
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

from .base_adapter import DatasetValidationError

MAX_ARCHIVE_FILES = 100
MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024  # 100 MB
MAX_EXPANSION_RATIO = 50.0


def _validate_member_path(member_name: str) -> str:
    """Reject absolute paths, drive prefixes, and '..' path traversal."""
    normalized = member_name.replace("\\", "/")
    if normalized.startswith("/") or (len(normalized) >= 2 and normalized[1] == ":"):
        raise DatasetValidationError(f"Archive member '{member_name}' uses an unsafe absolute path.")
    parts = PurePosixPath(normalized).parts
    if ".." in parts:
        raise DatasetValidationError(f"Archive member '{member_name}' contains unsafe path traversal ('..').")
    return Path(normalized).name


def extract_archive_entries(
    raw_bytes: bytes,
    filename: str,
    detected_format: str,
    *,
    max_files: int = MAX_ARCHIVE_FILES,
    max_uncompressed_bytes: int = MAX_UNCOMPRESSED_BYTES,
    max_expansion_ratio: float = MAX_EXPANSION_RATIO,
) -> list[tuple[str, bytes]]:
    """Safely extract regular files from zip/tar/tar.gz/gz in memory."""
    if not raw_bytes:
        raise DatasetValidationError(f"Archive '{filename}' is empty.")

    compressed_size = max(len(raw_bytes), 1)
    entries: list[tuple[str, bytes]] = []
    total_uncompressed = 0

    if detected_format == "zip":
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
                infos = [info for info in zf.infolist() if not info.is_dir()]
                if len(infos) > max_files:
                    raise DatasetValidationError(
                        f"Archive '{filename}' contains {len(infos)} files, exceeding limit ({max_files})."
                    )
                for info in infos:
                    safe_name = _validate_member_path(info.filename)
                    if not safe_name or safe_name.startswith(".") or info.filename.startswith("__MACOSX"):
                        continue
                    total_uncompressed += info.file_size
                    if total_uncompressed > max_uncompressed_bytes:
                        raise DatasetValidationError(
                            f"Archive '{filename}' uncompressed size exceeds {max_uncompressed_bytes} bytes."
                        )
                    if total_uncompressed / compressed_size > max_expansion_ratio and total_uncompressed > 1024 * 1024:
                        raise DatasetValidationError(
                            f"Archive '{filename}' expansion ratio exceeds safety limit ({max_expansion_ratio}x)."
                        )
                    with zf.open(info, "r") as member_fp:
                        data = member_fp.read(max_uncompressed_bytes + 1)
                    if len(data) > max_uncompressed_bytes:
                        raise DatasetValidationError(f"Archive member '{info.filename}' exceeds size limit.")
                    entries.append((safe_name, data))
        except zipfile.BadZipFile as exc:
            raise DatasetValidationError(f"Corrupted ZIP archive '{filename}': {exc}") from exc

    elif detected_format in ("tar", "tar.gz"):
        mode = "r:gz" if detected_format == "tar.gz" else "r:"
        try:
            with tarfile.open(fileobj=io.BytesIO(raw_bytes), mode=mode) as tf:
                members = [m for m in tf.getmembers() if m.isfile()]
                if len(members) > max_files:
                    raise DatasetValidationError(
                        f"Archive '{filename}' contains {len(members)} files, exceeding limit ({max_files})."
                    )
                for member in members:
                    safe_name = _validate_member_path(member.name)
                    if not safe_name or safe_name.startswith("."):
                        continue
                    total_uncompressed += member.size
                    if total_uncompressed > max_uncompressed_bytes:
                        raise DatasetValidationError(
                            f"Archive '{filename}' uncompressed size exceeds {max_uncompressed_bytes} bytes."
                        )
                    if total_uncompressed / compressed_size > max_expansion_ratio and total_uncompressed > 1024 * 1024:
                        raise DatasetValidationError(
                            f"Archive '{filename}' expansion ratio exceeds safety limit ({max_expansion_ratio}x)."
                        )
                    extracted = tf.extractfile(member)
                    if extracted is None:
                        continue
                    data = extracted.read(max_uncompressed_bytes + 1)
                    if len(data) > max_uncompressed_bytes:
                        raise DatasetValidationError(f"Archive member '{member.name}' exceeds size limit.")
                    entries.append((safe_name, data))
        except tarfile.TarError as exc:
            raise DatasetValidationError(f"Corrupted TAR archive '{filename}': {exc}") from exc

    elif detected_format == "gz":
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw_bytes), mode="rb") as gf:
                data = gf.read(max_uncompressed_bytes + 1)
            if len(data) > max_uncompressed_bytes:
                raise DatasetValidationError(f"Gzip file '{filename}' exceeds uncompressed size limit.")
            if len(data) / compressed_size > max_expansion_ratio and len(data) > 1024 * 1024:
                raise DatasetValidationError(f"Gzip file '{filename}' expansion ratio exceeds safety limit.")
            inner_name = filename[:-3] if filename.lower().endswith(".gz") else f"{filename}.dat"
            entries.append((_validate_member_path(inner_name), data))
        except Exception as exc:
            if isinstance(exc, DatasetValidationError):
                raise
            raise DatasetValidationError(f"Corrupted GZIP file '{filename}': {exc}") from exc

    else:
        raise DatasetValidationError(f"Unsupported archive format '{detected_format}'.")

    if not entries:
        raise DatasetValidationError(f"Archive '{filename}' contained no readable sensor files.")
    return entries
