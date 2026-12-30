#!/usr/bin/env python3
"""Edit selected metadata of an existing .docx, leaving everything else untouched.

With no edit flags this saves a copy with every metadata field preserved. Metadata
options record explicit edits; only the fields you name are sent to the engine.

Run from a checkout with an engine binary::

    WORDCRAFT_CLI=/path/to/wordcraft-cli \\
        python examples/edit_existing_metadata.py input.docx output.docx \\
        --title "Revised Title" --author "A. Author" --custom Grant=12345
"""

from __future__ import annotations

import argparse
from pathlib import Path

from wordcraft import Document


def _parse_custom(value: str) -> tuple[str, str]:
    name, separator, text = value.partition("=")
    if not separator or not name.strip():
        raise argparse.ArgumentTypeError("custom properties must be NAME=VALUE")
    return name, text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", type=Path, help="existing .docx file")
    parser.add_argument("output", type=Path, help="file to save (may be the same as input)")
    parser.add_argument("--title")
    parser.add_argument("--subject")
    parser.add_argument("--author")
    parser.add_argument("--keywords")
    parser.add_argument("--comments")
    parser.add_argument("--category")
    parser.add_argument("--status")
    parser.add_argument("--company")
    parser.add_argument("--custom", action="append", type=_parse_custom, default=[], metavar="NAME=VALUE")
    parser.add_argument("--list", action="store_true", help="print the current metadata snapshot")
    args = parser.parse_args(argv)

    source = args.input.expanduser().resolve()
    destination = args.output.expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)

    with Document.open(source) as doc:
        props = doc.properties
        if args.list:
            for key, value in props.snapshot().items():
                print(f"{key}: {value}")

        if args.title is not None:
            props.title = args.title
        if args.subject is not None:
            props.subject = args.subject
        if args.author is not None:
            props.author = args.author
        if args.keywords is not None:
            props.keywords = args.keywords
        if args.comments is not None:
            props.comments = args.comments
        if args.category is not None:
            props.category = args.category
        if args.status is not None:
            props.status = args.status
        if args.company is not None:
            props.company = args.company
        for name, value in args.custom:
            props.custom[name] = value

        changes = props.pending()
        result = doc.save(destination)

    print(f"saved: {result.path}")
    if changes:
        print(f"explicit metadata edits applied: {', '.join(sorted(changes))}")
    else:
        print("no metadata edits requested; existing metadata preserved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
