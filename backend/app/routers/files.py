from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pathlib import Path
import os

from ..auth import require_any_permission

router = APIRouter(prefix="/api/files", tags=["files"])
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "./uploads")).resolve()
SENSITIVE_PREFIXES = ("id_proofs/", "signatures/")


def _safe_upload_path(file_path: str) -> Path:
    normalized = file_path.replace("\\", "/").lstrip("/")
    if ".." in Path(normalized).parts:
        raise HTTPException(status_code=400, detail="Invalid file path")
    if not normalized.startswith(SENSITIVE_PREFIXES):
        raise HTTPException(status_code=403, detail="Only protected customer documents are served here")
    target = (UPLOAD_DIR / normalized).resolve()
    try:
        target.relative_to(UPLOAD_DIR)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid file path")
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return target


@router.get("/{file_path:path}")
def get_protected_file(
    file_path: str,
    current_user=Depends(require_any_permission("customers.read", "checkins.read", "reports.view")),
):
    """Serve customer ID proofs and signatures only to authenticated staff/admin users.

    Logo/public assets remain under /uploads. Sensitive guest files are blocked from
    direct /uploads access by the application middleware in main.py.
    """
    target = _safe_upload_path(file_path)
    media_type = "image/png" if target.suffix.lower() == ".png" else None
    return FileResponse(target, media_type=media_type, filename=target.name)
