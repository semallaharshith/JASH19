"""Sample document endpoints, served from ../sample_documents/.

Each catalog entry carries id, title, description, files, and the
suggested upload settings (mode + per-file languages parallel to
files) so Try Sample can pre-fill single/comparison upload,
including Telugu (te) samples."""
import json
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

import config

router = APIRouter(prefix="/api/samples", tags=["samples"])


def _title(stem: str) -> str:
    return re.sub(r"[_-]+", " ", stem).strip().title()


def _catalog():
    """Return [{id, title, description, files:[filename]}].

    Supports an optional samples.json/manifest.json manifest, sample
    subdirectories, and flat files grouped by a leading sampleN_ prefix.
    """
    root = config.sample_dir()
    if not root.exists():
        return []
    for manifest_name in ("samples.json", "manifest.json"):
        manifest = root / manifest_name
        if manifest.exists():
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
                samples = data.get("samples", data) \
                    if isinstance(data, dict) else data
                return [{
                    "id": str(s.get("id") or s.get("title", "sample")),
                    "title": s.get("title", "Sample"),
                    "description": s.get("description", ""),
                    "files": list(s.get("files") or []),
                    # Suggested upload settings for Try Sample:
                    # mode single|comparison and per-file languages
                    # parallel to files (auto|en|hi|bn|as|te).
                    "mode": s.get("mode") or (
                        "comparison"
                        if len(s.get("files") or []) > 1 else "single"),
                    "languages": list(s.get("languages") or []),
                } for s in samples]
            except (ValueError, AttributeError):
                break
    groups = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name.startswith("."):
            continue
        relative = path.relative_to(root)
        if len(relative.parts) > 1:
            sample_id = relative.parts[0]
        else:
            match = re.match(r"(sample\d+)[_-]", path.stem, re.IGNORECASE)
            sample_id = match.group(1).lower() if match else path.stem
        groups.setdefault(sample_id, []).append(path.name)
    return [{
        "id": sample_id,
        "title": _title(sample_id),
        "description": ("Comparison set: " + ", ".join(files))
        if len(files) > 1 else f"Sample document: {files[0]}",
        "files": files,
        "mode": "comparison" if len(files) > 1 else "single",
        "languages": [],
    } for sample_id, files in sorted(groups.items())]


@router.get("")
def list_samples():
    return {"samples": _catalog()}


@router.get("/{sample_id}/download/{filename}")
def download_sample(sample_id: str, filename: str):
    root = config.sample_dir().resolve()
    safe_name = Path(filename).name
    for candidate in root.rglob(safe_name):
        resolved = candidate.resolve()
        if root in resolved.parents and resolved.is_file():
            return FileResponse(resolved, filename=safe_name)
    raise HTTPException(404, "Sample file not found")
