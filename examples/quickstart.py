#!/usr/bin/env python3
"""Create a small document, edit its metadata, save it and export previews.

Run from a checkout with an engine binary::

    WORDCRAFT_CLI=/path/to/wordcraft-cli python examples/quickstart.py --out build/quickstart
"""

from __future__ import annotations

import argparse
from pathlib import Path

from wordcraft import RGB, Document


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="quickstart-output", help="folder for generated files")
    args = parser.parse_args(argv)

    out = Path(args.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    with Document.new(root=out, author="Quickstart Author") as doc:
        doc.execute("text.insert", {"text": "WordCraft for Python"})
        doc.execute("para.style", {"style": "Heading 1"})

        doc.execute("text.newParagraph")
        doc.execute("text.insert", {"text": "A paragraph built through the real WordCraft engine. "})
        doc.execute("format.bold", {"value": True})
        doc.execute("text.insert", {"text": "Bold text"})
        doc.execute("format.bold", {"value": False})
        doc.execute("text.insert", {"text": " and a coloured span."})
        doc.execute("format.color", {"color": RGB.from_hex("#1F4E79").hex})
        doc.execute("para.justify")

        props = doc.properties
        props.title = "WordCraft Python Quickstart"
        props.subject = "Example document"
        props.author = "Quickstart Author"
        props.keywords = "docx, wordcraft, example"
        props.custom["Project"] = "WordCraft Python quickstart"

        saved = doc.save("quickstart.docx")
        pdf = doc.export_pdf("quickstart")
        page = doc.render_page(1, scale=1.5)
        page_path = page.save(out / "quickstart-page1.png")

    print(f"saved document: {saved.path}")
    print(f"exported PDF:   {pdf}")
    print(f"rendered page:  {page_path} ({page.width}x{page.height} px, {page.pages} page(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
