from __future__ import annotations

import csv
import shutil
import subprocess
import tempfile
from pathlib import Path

from whatsapp_bulk_sender import parse_contacts


def parse_contacts_for_ui(raw_text: str):
    valid, invalid = parse_contacts(raw_text)
    return {
        "valid": valid,
        "invalid": invalid,
        "valid_count": len(valid),
        "invalid_count": len(invalid),
    }


def attachment_preview_path(raw_path: str) -> str:
    path = Path(raw_path).expanduser()
    if not path.is_file():
        return ""

    suffix = path.suffix.lower()
    image_extensions = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
    video_extensions = {
        ".mp4",
        ".mov",
        ".3gp",
        ".m4v",
        ".avi",
        ".mkv",
        ".webm",
    }

    if suffix in image_extensions:
        return str(path)

    if suffix in video_extensions and shutil.which("ffmpeg"):
        preview_dir = Path(tempfile.gettempdir()) / "whatsapp_sender_previews"
        preview_dir.mkdir(parents=True, exist_ok=True)
        output = preview_dir / f"{path.stem}-{path.name[:20]}.jpg"
        if not output.exists():
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(path),
                    "-frames:v",
                    "1",
                    "-q:v",
                    "2",
                    str(output),
                ],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        if output.exists():
            return str(output)

    return ""


def read_report_rows(report_path: str):
    path = Path(report_path).expanduser()
    if not path.is_file() or path.suffix.lower() != ".csv":
        return {"columns": [], "rows": []}
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            rows = [dict(row) for row in reader]
        columns = reader.fieldnames or []
        return {"columns": columns, "rows": rows}
    except Exception:
        return {"columns": [], "rows": []}


def export_csv_copy(source_path: str, destination_path: str) -> str:
    source = Path(source_path).expanduser()
    destination = Path(destination_path).expanduser()
    if not source.is_file():
        raise FileNotFoundError(source_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return str(destination)
