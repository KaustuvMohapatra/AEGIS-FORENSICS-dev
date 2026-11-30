"""Upload validation and evidence-file storage.

Uploads are accepted only if they decode as one of a small set of image
formats. The stored file's extension comes from the *decoded* format, never
from the client-supplied filename, so nothing but images is ever served from
/uploads (previously an ``evil.html`` upload was stored and served as HTML).
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import tempfile

from fastapi import HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

# Decoded PIL format → extension used on disk.
ALLOWED_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "TIFF": ".tif"}

MAX_UPLOAD_BYTES = int(float(os.getenv("AEGIS_MAX_UPLOAD_MB", "20")) * 1024 * 1024)

_HEX64 = re.compile(r"^[0-9a-f]{64}$")


async def read_upload(file: UploadFile, max_bytes: int = MAX_UPLOAD_BYTES) -> bytes:
    """Read the upload in chunks, refusing anything larger than ``max_bytes``."""
    chunks, size = [], 0
    while chunk := await file.read(1024 * 1024):
        size += len(chunk)
        if size > max_bytes:
            raise HTTPException(413, f"File too large. Maximum upload size is {max_bytes // (1024 * 1024)} MB.")
        chunks.append(chunk)
    if size == 0:
        raise HTTPException(400, "Uploaded file is empty.")
    return b"".join(chunks)


def inspect_image(contents: bytes) -> str:
    """Return the on-disk extension for a valid image, or raise HTTP 415/400."""
    try:
        with Image.open(io.BytesIO(contents)) as img:
            fmt = img.format
            img.verify()  # structural check (chunk CRCs etc.)
        # verify() does not decode pixel data, so a truncated file can pass it
        # and then fail mid-inference. A full decode here rejects it up front.
        with Image.open(io.BytesIO(contents)) as img:
            img.load()
    except Image.DecompressionBombError:
        raise HTTPException(400, "Image dimensions are too large to process safely.")
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise HTTPException(415, "File is not a readable image. Upload a JPEG, PNG, WebP or TIFF.")
    if fmt not in ALLOWED_FORMATS:
        raise HTTPException(415, f"Unsupported image format '{fmt}'. Upload a JPEG, PNG, WebP or TIFF.")
    return ALLOWED_FORMATS[fmt]


def sha256_hex(contents: bytes) -> str:
    return hashlib.sha256(contents).hexdigest()


def check_client_hash(client_hash: str | None, server_hash: str) -> bool | None:
    """Compare the hash the browser computed at capture time with ours.

    Returns None if the client sent none, True on a match, and raises 422 on a
    mismatch (the bytes changed between the officer's device and the server).
    """
    if client_hash is None or client_hash.strip() == "":
        return None
    client_hash = client_hash.strip().lower()
    if not _HEX64.match(client_hash):
        raise HTTPException(422, "client_hash must be a 64-character hex SHA-256 digest.")
    if client_hash != server_hash:
        raise HTTPException(
            422,
            "Integrity failure in transit: the SHA-256 computed on the capture device does not "
            "match the file the server received. Nothing was recorded; re-capture and resend.",
        )
    return True


def store_upload(contents: bytes, upload_dir: str, ext: str, file_hash: str) -> str:
    """Write the evidence file named by its full SHA-256 and return that filename.

    If a file with that name already exists it is left untouched: rewriting it
    would silently "repair" a tampered copy and hide the tampering from the
    integrity checker.
    """
    saved_filename = f"{file_hash}{ext}"
    final_path = os.path.join(upload_dir, saved_filename)
    if not os.path.exists(final_path):
        fd, tmp_path = tempfile.mkstemp(dir=upload_dir, prefix=".incoming-")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(contents)
            os.replace(tmp_path, final_path)  # atomic: never a half-written evidence file
        except BaseException:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise
    return saved_filename
