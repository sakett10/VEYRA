"""Content + extension format detection and encoding inspection."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FormatDetectionResult:
    format_name: str
    extension: str
    is_binary: bool
    encoding: str | None
    confidence: str


def detect_text_encoding(raw_bytes: bytes) -> str | None:
    """Attempt strict decoding with common text encodings; return None if binary."""
    if b"\x00" in raw_bytes[:8192]:
        return None
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            sample = raw_bytes[:65536].decode(enc)
            # Check printable ratio
            non_printable = sum(
                1 for ch in sample if ord(ch) < 32 and ch not in ("\n", "\r", "\t")
            )
            if len(sample) > 0 and non_printable / len(sample) > 0.05:
                return None
            return enc
        except UnicodeDecodeError:
            continue
    return None


def detect_format(filename: str, raw_bytes: bytes) -> FormatDetectionResult:
    """Detect format using magic bytes first, then extension and text inspection."""
    lower = filename.lower()
    ext = "".join(Path(lower).suffixes[-2:]) if lower.endswith(".tar.gz") else Path(lower).suffix
    head = raw_bytes[:64]

    # 1. Magic-byte signatures
    if head.startswith(b"PK\x03\x04") or head.startswith(b"PK\x05\x06"):
        if ext == ".xlsx":
            return FormatDetectionResult("xlsx", ext, True, None, "magic+ext")
        if ext == ".npz":
            return FormatDetectionResult("npz", ext, True, None, "magic+ext")
        return FormatDetectionResult("zip", ext or ".zip", True, None, "magic")
    if head.startswith(b"\x1f\x8b"):
        if ext in (".tar.gz", ".tgz"):
            return FormatDetectionResult("tar.gz", ext, True, None, "magic+ext")
        return FormatDetectionResult("gz", ext or ".gz", True, None, "magic")
    if len(raw_bytes) > 265 and raw_bytes[257:262] == b"ustar":
        return FormatDetectionResult("tar", ext or ".tar", True, None, "magic")
    if head.startswith(b"PAR1"):
        return FormatDetectionResult("parquet", ext or ".parquet", True, None, "magic")
    if head.startswith(b"FEA1") or head.startswith(b"ARROW1"):
        return FormatDetectionResult("feather", ext or ".feather", True, None, "magic")
    if head.startswith(b"\x93NUMPY"):
        return FormatDetectionResult("npy", ext or ".npy", True, None, "magic")
    if head.startswith(b"\x89HDF\r\n\x1a\n"):
        return FormatDetectionResult("hdf5", ext or ".h5", True, None, "magic")
    if head.startswith(b"MATLAB "):
        return FormatDetectionResult("mat", ext or ".mat", True, None, "magic")
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return FormatDetectionResult("xls", ext or ".xls", True, None, "magic")

    # 2. Text vs binary inspection
    enc = detect_text_encoding(raw_bytes)
    if enc is not None:
        stripped = raw_bytes[:1024].decode(enc, errors="ignore").lstrip()
        if ext == ".csv":
            return FormatDetectionResult("csv", ext, False, enc, "ext+text")
        if ext == ".tsv":
            return FormatDetectionResult("tsv", ext, False, enc, "ext+text")
        if ext == ".jsonl" or (ext == ".json" and "\n" in stripped and stripped.startswith("{")):
            if ext == ".jsonl":
                return FormatDetectionResult("jsonl", ext, False, enc, "ext+text")
        if ext == ".json" or stripped.startswith(("{", "[")):
            return FormatDetectionResult("json", ext or ".json", False, enc, "content+text")
        if ext == ".xml" or stripped.startswith("<"):
            return FormatDetectionResult("xml", ext or ".xml", False, enc, "content+text")
        if ext == ".32":
            return FormatDetectionResult("32_text", ext, False, enc, "ext+text")
        if ext in (".txt", ".dat"):
            return FormatDetectionResult(ext.lstrip("."), ext, False, enc, "ext+text")
        return FormatDetectionResult("text", ext or ".txt", False, enc, "text_fallback")

    # 3. Binary fallback
    if ext == ".32":
        return FormatDetectionResult("32_binary", ext, True, None, "ext+binary")
    if ext == ".mat":
        return FormatDetectionResult("mat", ext, True, None, "ext+binary")
    return FormatDetectionResult("unknown_binary", ext, True, None, "binary_unknown")
