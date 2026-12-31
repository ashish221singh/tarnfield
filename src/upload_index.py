"""Bounded, short-lived document extraction worker for the local test desk."""

import json
import resource
import sys
from io import BytesIO
from zipfile import ZipFile

from pypdf import PdfReader

from .evidence import index


def extract(ext, raw):
    if ext == "pdf":
        if not raw.startswith(b"%PDF-"):
            raise ValueError("Choose a valid PDF.")
        pdf = PdfReader(BytesIO(raw), strict=True)
        if pdf.is_encrypted:
            raise ValueError("Remove password protection first.")
        if not 1 <= len(pdf.pages) <= 16:
            raise ValueError("Use a PDF with 1–16 pages.")
        if any(k in pdf.trailer["/Root"] for k in ["/OpenAction", "/AA", "/AF"]):
            raise ValueError("Export a plain PDF without actions or embedded files.")
        result = index("upload.pdf", raw)
        if not result.get("pages") or result.get("manual_pages"):
            raise ValueError("Use a searchable PDF with readable text on every page.")
    else:
        with ZipFile(BytesIO(raw)) as book:
            if (
                "xl/workbook.xml" not in book.namelist()
                or len(book.infolist()) > 128
                or any(
                    item.flag_bits & 1
                    or any(
                        token in item.filename.lower()
                        for token in ("vba", "embeddings", "externallinks", "activex")
                    )
                    for item in book.infolist()
                )
            ):
                raise ValueError("Use a plain XLSX workbook without macros or links.")
        result = index("upload.xlsx", raw)
    if len(json.dumps(result, default=str)) > 48000:
        raise ValueError("Reduce this file to the relevant pages or rows.")
    return result


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (6, 7))
    if sys.platform.startswith("linux"):
        resource.setrlimit(resource.RLIMIT_AS, (768 * 1024**2, 768 * 1024**2))
    try:
        print(
            json.dumps(
                extract(sys.argv[1], sys.stdin.buffer.read()),
                default=str,
                allow_nan=False,
            )
        )
    except Exception as exc:  # noqa: BLE001 - sanitize all parser exceptions at the subprocess boundary
        safe = {
            "Protected PDF",
            "Use a searchable PDF with readable text on every page.",
            "Use a PDF with 1–16 pages.",
            "Choose a valid PDF.",
            "Remove password protection first.",
            "Export a plain PDF without actions or embedded files.",
            "Use a plain XLSX workbook without macros or links.",
            "Reduce this file to the relevant pages or rows.",
        }
        print(
            json.dumps(
                {
                    "error": str(exc)
                    if str(exc) in safe
                    else "Export a readable PDF or a single-sheet XLSX with values only."
                }
            )
        )
