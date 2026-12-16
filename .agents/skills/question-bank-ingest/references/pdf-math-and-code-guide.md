# PDF Math, Code, and Pure Figure Digitization Guide

## 1. Symbol / Wingdings / MT-Extra Private Use Area (`\uE000`–`\uF8FF`)

CEEC (學測) and Word-exported school exam PDFs frequently encode mathematical operators and Greek letters in Windows `SymbolMT`, `MT-Extra`, or `Wingdings` mapped to `0xF020`–`0xF0FF`:

- Always pass PDF spans through `scripts.pdf_digitizer.normalize_pua_text(span['text'], span['font'])` or `extract_clean_page_text(page)` rather than raw `page.get_text()`.
- High-frequency codepoints handled automatically by `SYMBOL_PUA_MAP`:
  - Operators: `0xF02B` (`+`), `0xF02D` (`−`), `0xF03D` (`=`), `0xF03C` (`<`), `0xF03E` (`>`), `0xF0B1` (`±`), `0xF0B4` (`×`), `0xF0B8` (`÷`), `0xF0D7` (`⋅`), `0xF0A3` (`≤`), `0xF0B3` (`≥`), `0xF0B9` (`≠`), `0xF0BB` (`≈`)
  - Geometry & sets: `0xF0B0` (`°`), `0xF0D0` (`∠`), `0xF05E` (`⊥`), `0xF0CE` (`∈`), `0xF0C7` (`∩`), `0xF0C8` (`∪`)
  - Greek: `0xF044` (`Δ`), `0xF047` (`Γ`), `0xF053` (`Σ`), `0xF057` (`Ω`), `0xF061`–`0xF07A` (`α`..`ω`)
  - Multi-part matrix brackets (`0xF0E6`–`0xF0FE`): middle extension glyphs (`0xF0E7`, `0xF0EA`, `0xF0F7`, `0xF0FA`) map to empty string so multi-row brackets don't inject garbage characters.

## 2. Two-Column Code Extraction (APCS Concept PDFs)

Official APCS concept PDFs place prose stem + `(A)`..`(D)` choices on the left (`x < 265pt`) and C/Python source code on the right (`x >= 265pt`):

- Use `scripts.pdf_digitizer.parse_apcs_concept_pdf(pdf_path, exam_name, lang)`.
- Preserve visual indentation by computing `round((line_x0 - min_code_x0) / 14.0) * 4` spaces whenever leading spaces are not embedded in the PDF text span.
- Wrap extracted code in ```` ```python ```` or ```` ```c ```` so Study's `IdeCodeBlock` renders line numbers, indentation guides, and syntax highlighting.
- Replace directional prose cues like `右側函式` / `右側程式` with `下方函式` / `下方程式`.

## 3. Pure Figure Cropping (Option A Policy)

- Never render an entire PDF page or crop a region containing the question stem and `(A)`..`(E)` option text as a substitute for digitization.
- Use `extract_pure_figures_in_band(doc, page_idx, y0, y1, source_sha256, rendered_dir)`:
  - Crops embedded raster diagrams (`page.get_image_rects(xref)`) excluding header logos (`y1 < 68`) and full-page scans (`width > 0.92 * page_width`).
  - Falls back to clustered vector drawings (`len(draw_rects) >= 4`) for pure vector circuits/geometry plots.
  - When options themselves are graphs (`options_in_original`), crop the pure graph region(s) and set clear option labels (`圖 (A)`..`圖 (E)` or `(1)`..`(5)`).
