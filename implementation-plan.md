# Implementation Plan

Last reviewed: 2026-12-02 (checked against the code).

This file holds the roadmap and status; the README describes only what works. The previous plan, with the history
of 2025-2026, is in
[archive/completed_implementation_plans/implementation-plan-2025-2026.md](archive/completed_implementation_plans/implementation-plan-2025-2026.md).
Detailed history is in git.

## Current state

### Paper processing

- Daemon watches the scanner folder (polling observer, works on `/mnt/*`), with `--status`, `--stop`,
  `--force-stop`, `--restart`, and a lock against a second daemon (local and remote).
- Preprocessing before extraction: document separator, two-up split with gutter detection (portrait pages kept),
  trim, border removal, rotation, PDF preview menu with next-file option.
- Metadata: identifier extraction (DOI, arXiv, JSTOR, URL, with OCR variants), GROBID on the first two pages,
  Ollama fallback (`gemma4:e4b`), language from filename prefix.
- Online lookup: CrossRef, OpenAlex, arXiv, PubMed, ordered by `[API_PRIORITIES]`; JSTOR with session cookies.
- Local Zotero search in `zotero.sqlite` (read-only, retries on lock): authors with initials and `Last, First`,
  typed author names, weak matches as suggestions, fallback on DOI/URL/title/year; journal validation.
- Enrichment of existing items with match policy, enrichment planner and review page; document type aliases
  (`document_types.conf`); DOI provenance.
- Page-based navigation with one step back (`z`), timeouts on prompts, owned SumatraPDF window.
- Filename generation, publications-first reuse by hash, conflict menu, linked files with Windows paths,
  create item without PDF, scanned-papers CSV log.

### Book processing

- ISBN from photos (barcode, then OCR strategies), metadata from OpenLibrary, Google Books and national
  libraries, Zotero add/remove with tag groups, manual ISBN search.

### Tools and infrastructure

- `add_text_layer.py` (ocrmypdf), `pdf_self_fixer.py`, Zotero maintenance scripts (author name order, linked PDF
  content type, backfill from logs, arXiv import).
- Config: `config.conf` < `config.personal.conf`, `document_types.conf`, `national_library_config.yaml`.
- pytest suite in `tests/` with per-test timeout and a temp `publications_dir`.
- Daemon modules in `shared_tools/daemon/` (modularization phases 1-5 done, see
  [plans/IMPLEMENTATION_STATUS.md](plans/IMPLEMENTATION_STATUS.md)).

## Open work

Ordered by priority. Each item is still open in the code as of the review date.

1. **Known bugs.** `BUG-20260324-01` (enrichment review not shown) and `BUG-20260324-02` (restart/back
   regressions) are still `triaged` in [docs/BUG_BACKLOG.md](docs/BUG_BACKLOG.md). Check whether later fixes
   solved them, then close or fix.
2. **Shrink the daemon script.** `scripts/paper_processor_daemon.py` is still about 14,000 lines. Modularization
   phase 6 (cleanup, 10 chunks) is pending: move the remaining logic into `shared_tools/daemon/`.
3. **Daemon shutdown and PID file.**
   - `atexit` fallback that removes `.daemon.pid`
   - rewrite the PID file periodically while running
   - treat `on_moved` events as new files (some scanners write, then rename)
   - `scripts/stop_scanner_daemon.bat` calling `--stop` from Windows
4. **Book script on the shared API layer.** `scripts/add_or_remove_books_zotero.py` still calls OpenLibrary,
   Google Books and the Norwegian library directly; move it to `shared_tools/api/config_driven_manager.py`.
5. **Publisher normalization.** Journals are validated against Zotero; publishers are not. Build a list from the
   local Zotero database with aliases and fuzzy suggestions in the prompts.
6. **Local Zotero database guardrail.** Check the Zotero schema version and fall back to API-only search when it
   is unknown, so a Zotero upgrade cannot break the search silently.
7. **Tests.** Sample-PDF fixtures (see [docs/future_pdf_fixtures.md](docs/future_pdf_fixtures.md)) and an
   end-to-end test of one scan. Optional: CI on GitHub Actions for the tests that need no network.
8. **Measure metadata quality.** Run the pipeline on a sample of existing PDFs per document type and compare
   with the Zotero metadata; fix the largest error sources first.

## Ideas (not planned)

Keep these only as long as they still seem worth it.

- Batch enrichment of existing Zotero items with missing abstracts, keywords or DOIs.
- Faster processing with p1: local copy of the scan, parallel GROBID
  ([docs/DISTRIBUTED_PROCESSING_OPTIMIZATION.md](docs/DISTRIBUTED_PROCESSING_OPTIMIZATION.md)).
- GPU OCR on p1 (EasyOCR/PaddleOCR). The PaddleOCR experiment is on branch `archive/paddleocr-experiment`; Epson
  OCR plus `add_text_layer.py` is good enough today.
- AI assist: OCR correction, separating handwritten notes (`document_classifier.py` already detects handwritten
  pages).
- Hybrid photo processing: one photo of a cover or title page, routed to the book or paper workflow.
- Persistent hash cache for files in `publications_dir`.
