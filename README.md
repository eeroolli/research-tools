# Research-Tools

Tools for getting academic papers and books into Zotero:

- **Paper processing**: a daemon watches the scanner folder, cleans up each scanned PDF, extracts metadata
  (GROBID, online APIs, Ollama fallback), lets you review it, and attaches the PDF to a new or existing Zotero item.
- **Book processing**: finds ISBNs in photos of books, looks up metadata, and adds the books to Zotero.

Roadmap and development status: [implementation-plan.md](implementation-plan.md).

## Requirements

- Conda env `research-tools` from [`environment.yml`](environment.yml) (WSL/Linux). A Windows env is only needed
  for some helper scripts (see below).
- [GROBID](GROBID_SETUP.md) for paper metadata. It can run on another machine (`[GROBID]` in `config.conf`).
- [Ollama](docs/ollama-network-sharing.md) as fallback for metadata extraction. It can also run on another
  machine (`[OLLAMA]`).
- Zotero: Web API key for writing, and the local `zotero.sqlite` for read-only search (`[PATHS] zotero_db_path`).

```bash
conda env create -f environment.yml
conda activate research-tools
cp config.conf config.personal.conf   # then fill in keys and paths, see Configuration
```

## Paper processing

### Quick start

1. **Start the daemon**
   - Windows: double-click `scripts/start_scanner_daemon_restart.vbs` (starts or restarts it)
   - WSL/Linux: `python scripts/paper_processor_daemon.py`
2. **Scan** to the scanner folder (`[PATHS] scanner_papers_dir`), or drop PDFs there.
3. **Review** each paper in the terminal menu.
4. **Stop** with Ctrl+C.

On Windows the daemon opens its own SumatraPDF window beside the terminal and reuses it for later papers without
stealing focus. See [docs/CONFIGURATION.md](docs/CONFIGURATION.md) for the optional `[PDF_VIEWER] sumatra_exe`
setting.

The first scan of the day takes about 60 seconds (services start, Python imports); later scans about 5 seconds.

### Epson scanner settings

- In Epson Capture Pro set Send → Destination → **Do Nothing**. Save the PDF to the watch folder only; the daemon
  picks it up.
- Text Enhancement: **off** (better OCR).
- Portrait: 400 dpi. Landscape two-up scans (split later): 600 dpi.

More: [SCANNER_SETUP.md](SCANNER_SETUP.md).

### What happens to each scan

1. **Preprocessing**, before any metadata extraction, so GROBID and DOI lookup read the corrected first page:
   - document separator check
   - two-up split, decided in this order:
     1. `_double` in the file name: always split (fast 50/50).
     2. No `_double`, but page 1 looks like a two-page spread: also split (fast 50/50).
     3. Otherwise: no split.

     Only landscape pages are split, and pages are clipped, not rasterized, so compression is kept. Details:
     [SCANNER_SETUP.md](SCANNER_SETUP.md#two-up-_double-scans-and-automatic-splitting)
   - optional page trim, then a PDF preview menu where you can switch to content-based gutter detection
     (outer-edge fallback for skewed scans), add dark-border removal, change the split or trim, or separate
     the PDF into several papers
2. **Metadata extraction**: GROBID on the first two pages (avoids authors from the reference list), document type
   detection, keywords, publisher, volume, issue, pages, language, conference info. Ollama is used when GROBID
   is unavailable.
3. **Zotero search** in the local database by author, with a fallback search on DOI, URL, title and year.
   Weak name matches are shown as unconfirmed suggestions. You can type author names yourself.
4. **Existing item chosen**: online search (CrossRef, OpenAlex, arXiv, PubMed) and an **Enrichment Review** page.
   Auto-accept applies fill-only updates by default; manual review lets you pick fields, including explicit
   overwrites. Thresholds and field policy: [`[ENRICHMENT]`](docs/CONFIGURATION.md#enrichment).
5. **Metadata comparison**: side by side, with field-by-field merging, or create a new item instead.
6. **Tags**: tag groups, online tags, custom tags.
7. **Filename**: choose Zotero- or scan-based, or type your own; it is validated and sanitized.
8. **Attach**: the preprocessed PDF is copied to `publications_dir` and linked to the Zotero item. Name conflicts
   are resolved interactively.

Every scan is logged to the scanned-papers CSV log. A lock prevents two daemons from running at once (checked
locally and on the remote host).

### Document types and DOI lookup

- **Type aliases:** labels such as `journal-article`, `article-journal` and `journal_article` are mapped to
  Zotero `itemType` values through [`document_types.conf`](document_types.conf). Equivalent aliases do not cause
  a conflict; configured partial matches score `0.3`. See
  [Document type mappings](docs/CONFIGURATION.md#document-type-mappings). Restart the daemon after changes.
- **DOI provenance:** only a DOI from an online API result (`doi_source: online`) or an existing Zotero item
  (`doi_source: zotero`) triggers a direct DOI lookup. A GROBID-extracted DOI is kept but does not drive the
  lookup, because OCR errors can produce a wrong identifier.

## Book processing

1. Photograph the ISBN or barcode area in good light.
2. Move the photos to the photo folder (`[PATHS] scan_folder`).
3. `python scripts/find_isbn_from_photos.py`: barcode detection (pyzbar) first, OCR with several preprocessing
   strategies if that fails. Processed photos go to `done/` or `failed/`.
4. `python scripts/add_or_remove_books_zotero.py`: looks up metadata (OpenLibrary, Google Books, national
   libraries) and adds the books to Zotero with tag groups (`[TAG_GROUPS]`).

For a single ISBN typed by hand: `python scripts/manual_isbn_metadata_search.py`.

## Other tools

### PDF

- **`add_text_layer.py`**: adds a searchable Tesseract text layer (ocrmypdf) and keeps the page images. Details
  below.
- **`pdf_self_fixer.py`**: split, trim and border removal for a single PDF, outside the daemon.
- **`process_pdf_unpaper.py`**: cleans scanned pages with unpaper.
- **`ocr_pdf.py`**: English OCR with automatic rotation; falls back silently, so do not use it for text layers.
- **`create_searchable_pdf.py`**: OCR with EasyOCR, PaddleOCR or Nougat; re-rasterizes pages.

#### Searchable text layer (`add_text_layer.py`)

Output is a sibling `{stem}_ocr.pdf`; the source is never overwritten.

```bash
# conda research-tools / research-tools-win, or .venv-win with ocrmypdf, tesseract, and gs on PATH
python scripts/add_text_layer.py INPUT.pdf
python scripts/add_text_layer.py INPUT.pdf --pages 1-3 --txt
python scripts/add_text_layer.py INPUT.pdf --redo-ocr
python scripts/add_text_layer.py INPUT.pdf --force-ocr
python scripts/add_text_layer.py INPUT.pdf --clean   # unpaper; WSL research-tools if win-64 lacks it
```

Existing text: default `--skip-text` (OCR pages with no layer). `--redo-ocr` replaces OCR-looking text and cannot
be combined with `--deskew` or `--clean` (ocrmypdf limitation); the CLI omits deskew for `--redo-ocr` unless you
pass `--deskew`, which then errors. Use `--force-ocr` if you need deskew (it rasterizes every page). `--clean` is
off by default (unpaper can help noisy photocopies and can also damage thin strokes); if you pass it and `unpaper`
is missing, the command fails with a WSL/apt or conda hint.

Prefer whichever env already has `ocrmypdf`, `tesseract`, and `gs`. The wrapper sets `TESSDATA_PREFIX` from conda
`share/tessdata` when that env var is missing (PowerShell often does not inherit conda-forge's `env_vars.d` JSON)
and copies `configs/` from `Library/share/tessdata` when conda splits those trees. If `ocrmypdf` fails on import
with `cannot import name '_ASCII_CHAR_INFO' from 'charset_normalizer.md'`, leftover pip `.pyd` files are shadowing
conda's `charset-normalizer`: `pip uninstall charset-normalizer`, delete `md*.pyd` under site-packages, then
`conda install -c conda-forge --force-reinstall charset-normalizer`.

### Zotero library maintenance

All of these are safe to re-run; the ones that write default to a dry run or ask first.

- **`fix_zotero_author_name_order.py`**: turns one-field names like `Brendon Swedlow` into `Swedlow, Brendon`.
  Scan, confirm, back up, apply. Guide: [docs/fix_zotero_author_name_order.md](docs/fix_zotero_author_name_order.md).
- **`fix_zotero_linked_pdf_attachment_titles.py`**: sets `contentType=application/pdf` on linked PDF
  attachments so Zotero shows the PDF icon. `--apply` after reviewing the dry run.
- **`backfill_missing_zotero_pdfs_from_logs.py`**: re-attaches PDFs that the scanned-papers log says were
  processed but that are missing in Zotero.
- **`import_arxiv_papers.py`**: batch import of arXiv papers: downloads the PDFs to `publications_dir` and
  creates or links the Zotero items. `--dry-run` (default) writes a manifest CSV; `--apply` does it.

### Logs

- **`repopulate_scanned_papers_log.py`**: rebuilds the scanned-papers CSV log from text logs and folder scans.
- **`process_scanned_papers.py`**: batch mode without Zotero: extracts metadata for every PDF in the scanner
  folder, renames to `Author_Year_Title.pdf`, and moves to `done/` or `failed/`. The daemon is the normal route.

### JSTOR metadata (requires session cookies)

JSTOR pages are protected; supply your own browser cookies for `JSTORClient`:

1. In a browser logged into JSTOR, copy the request as cURL for a JSTOR page (e.g. `stable/353415`).
2. Take the whole `Cookie` header string (including HttpOnly entries) from that cURL.
3. Run with environment variables:

```bash
export JSTOR_COOKIE_HEADER="name1=value1; name2=value2; ..."
export JSTOR_REFERER="https://www.jstor.org/stable/353415"   # optional override
export JSTOR_HEADERS_JSON='{"user-agent": "...", "sec-ch-ua": "..."}'   # optional header override
python tests/Test_JSTOR_DOI_Extraction.py
```

## Configuration

- **`config.conf`** (committed): defaults and placeholders.
- **`config.personal.conf`** (gitignored, wins): your keys and paths.
- **`document_types.conf`**: document type aliases.
- **`shared_tools/api/national_library_config.yaml`**: endpoints and field mappings for the metadata APIs.

Main sections of `config.conf`: `[PATHS]`, `[APIS]` (Zotero and CrossRef), `[API_PRIORITIES]` (order of
CrossRef, OpenAlex, arXiv, PubMed), `[ENRICHMENT]`, `[GROBID]`, `[OLLAMA]`, `[DAEMON]`, `[TAG_GROUPS]`.

Setup: [CONFIG_SETUP.md](CONFIG_SETUP.md). All options: [docs/CONFIGURATION.md](docs/CONFIGURATION.md).

## Tests

```bash
conda run --no-capture-output -n research-tools pytest
```

- [`pytest.ini`](pytest.ini) collects only `tests/` and stops any test after 120 s.
- `tests/conftest.py` points `publications_dir` at an empty temp folder, so the tests do not touch your library.
- `test_filename_length.py` calls a real Ollama (about 4 minutes). Do not run two full suites at once.

## Documentation

- [Implementation Plan](implementation-plan.md): roadmap and status
- [Architecture](docs/ARCHITECTURE.md): daemon modules and how they fit together
- [Configuration reference](docs/CONFIGURATION.md) and [setup](CONFIG_SETUP.md)
- [Scanner setup](SCANNER_SETUP.md)
- [GROBID setup](GROBID_SETUP.md)
- [Ollama setup](docs/ollama-network-sharing.md)
- [GPU optimization](docs/gpu-optimization-suggestions.md)
- [Path utilities](scripts/PATH_UTILS_README.md): WSL/Windows path handling
- [Programming preferences](programming_preferences.md): coding standards for this repo

## License

MIT, see [LICENSE](LICENSE).

Note: several scripts use [PyMuPDF](https://pymupdf.readthedocs.io/), which is licensed under AGPL-3.0. If you
distribute a program that combines this code with PyMuPDF, the AGPL terms apply to that combined program.
