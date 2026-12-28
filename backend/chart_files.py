"""9.9 dev.5: "Chart this" (Windows). A CSV, TSV, text or Excel file into table rows for the shared chart rule
(media_core.chart_series, drawn by the page). Nothing is stored and nothing is sent anywhere."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import chat_files
import media_core as mc

MAX_BYTES = 10 * 1024 * 1024
EXT = {".csv", ".tsv", ".txt", ".xlsx"}


def read(name: str, data: bytes) -> dict[str, Any]:
    """{"name", "sheet", "rows"}: the first sheet of a workbook, or the whole text file. Raises ValueError."""
    ext = Path(str(name or "")).suffix.lower()
    if ext not in EXT:
        raise ValueError("Choose a CSV, TSV, text or Excel (.xlsx) file.")
    if not data:
        raise ValueError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise ValueError(f"The file is larger than {MAX_BYTES // (1024 * 1024)} MB.")
    sheet = None
    if ext == ".xlsx":
        try:
            parts = chat_files._xlsx(data)
        except chat_files.FileError as e:
            raise ValueError(str(e)) from e
        sheet = parts[0]["ref"].split("!", 1)[0] if parts else None
        rows = mc.rows_from_cells("\n".join(p["text"] for p in parts if p["ref"].split("!", 1)[0] == sheet))
    else:
        import transcripts
        text = transcripts._decode(data)                     # UTF-8 (with or without BOM), UTF-16 with BOM, else Latin-1
        rows = mc.parse_csv(text) if ext in (".csv", ".tsv") else mc.rows_from_text(text)
    if not rows:
        raise ValueError("No table was found in this file.")
    return {"name": Path(name).name, "sheet": sheet, "rows": rows}
