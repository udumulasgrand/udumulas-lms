from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pathlib import Path
import os

from ..auth import require_any_permission
from ..storage import read_bytes, content_type_for, StorageError

router = APIRouter(prefix="/api/files", tags=["files"])
SENSITIVE_PREFIXES = ("id_proofs/", "signatures/")


def _validate_key(file_path: str) -> str:
    """Normalize the requested key and ensure it points at a protected document."""
    normalized = file_path.replace("\\", "/").lstrip("/")
    if ".." in Path(normalized).parts:
        raise HTTPException(status_code=400, detail="Invalid file path")
    if not normalized.startswith(SENSITIVE_PREFIXES):
        raise HTTPException(status_code=403, detail="Only protected customer documents are served here")
    return normalized


@router.get("/{file_path:path}")
def get_protected_file(
    file_path: str,
    current_user=Depends(require_any_permission("customers.read", "checkins.read", "reports.view")),
):
    """Serve customer ID proofs and signatures only to authenticated staff/admin users.

    Files are read through the storage layer, so this works whether the bytes
    live on local disk (dev) or in Amazon S3 (production). The DB stores the
    same relative key in both cases, so nothing else changes.
    """
    key = _validate_key(file_path)
    try:
        content = read_bytes(key)
    except StorageError:
        raise HTTPException(status_code=404, detail="File not found")

    media_type = content_type_for(key)
    filename = os.path.basename(key)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )
