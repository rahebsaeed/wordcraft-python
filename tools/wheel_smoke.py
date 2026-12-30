#!/usr/bin/env python3
"""Smoke-test an installed wordcraft-docx (including its bundled engine).

Run outside the source tree (for example after installing the built wheel in a
clean virtual environment). It creates a document, edits and saves it, checks
the text and metadata after reopening, verifies that a content-only save keeps
metadata unchanged, exports a PDF, renders a PNG page and validates the package
with the engine's own structural validator.
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from wordcraft import Document, __engine_version__, resolve_cli


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="wheel-smoke", help="folder for generated files")
    args = parser.parse_args(argv)
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    with Document.new(root=out, author="Smoke Author") as doc:
        doc.execute("text.insert", {"text": "WordCraft wheel smoke test"})
        doc.properties.title = "Smoke Test Title"
        doc.properties.subject = "Bundled engine smoke test"
        doc.properties.author = "Smoke Author"
        doc.properties.custom["Check"] = "passed"
        saved = doc.save("smoke.docx")
        assert saved.saved and (out / "smoke.docx").is_file()
        pdf = doc.export_pdf("smoke")
        assert pdf.read_bytes().startswith(b"%PDF-")
        image = doc.render_page()
        assert image.png.startswith(b"\x89PNG\r\n\x1a\n")
        image.save(out / "smoke-page1.png")

    with Document.open("smoke.docx", root=out) as doc:
        assert "WordCraft wheel smoke test" in doc.text()
        props = doc.properties
        assert props.title == "Smoke Test Title"
        assert props.author == "Smoke Author"
        assert props.custom["Check"] == "passed"
        before = props.snapshot()
        doc.execute("text.insert", {"text": " Content-only edit."})
        preserved = doc.save("smoke-preserved.docx")
        assert preserved.saved

    with Document.open("smoke-preserved.docx", root=out) as doc:
        assert "Content-only edit." in doc.text()
        assert doc.properties.snapshot() == before

    engine = resolve_cli()
    for name in ("smoke.docx", "smoke-preserved.docx"):
        checked = subprocess.run([str(engine), "validate", str(out / name)], capture_output=True, text=True, timeout=60)
        assert checked.returncode == 0, checked.stdout + checked.stderr

    print(f"wheel smoke test passed: engine {__engine_version__}, files in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
