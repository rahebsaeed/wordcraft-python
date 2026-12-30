# Third-party notices and licence texts

The `wordcraft-docx` Python package is released under MIT OR Apache-2.0 (see
`../LICENSE-MIT` and `../LICENSE-APACHE`).

Platform wheels bundle a compiled `wordcraft-cli` engine built from the WordCraft
project. The engine embeds open-source fonts, spelling dictionaries and hyphenation
patterns, and links permissively licensed Rust libraries. This folder carries the
notices and licence texts that travel with the binary; the wheel installs them with
its package metadata under `.dist-info/`.

- `../NOTICE` — WordCraft's notice for the bundled material (fonts, language data,
  egui icons and the PDF writer). Paths such as `assets/fonts/OFL-*.txt` in that file
  refer to the WordCraft source tree; the matching licence texts are the `OFL-*.txt`
  files here.
- `../ATTRIBUTION.md` — WordCraft's per-asset attribution table.
- `OFL-*.txt` — SIL Open Font License 1.1 texts for the fonts embedded in the engine
  (the default document fonts and the craft-fonts set).
- `craft-fonts-ATTRIBUTION.md` — author and source of each font in the craft-fonts set.
- `craft-libs-NOTICE.txt`, `craft-libs-ATTRIBUTION.md` — notices for the craft-libs
  crates linked into the engine.
- `pdf-writer-LICENSE_MIT.txt`, `pdf-writer-LICENSE_APACHE.txt`,
  `pdf-writer-LICENSE-ICC.txt` — licences of the PDF writer backend.
- `SCOWL-LICENCE.txt` — notice for the SCOWL English dictionaries.
