# Research-Tools

A comprehensive system for processing academic papers and books with ISBN extraction, metadata lookup, and Zotero integration.

## Current Status

**✅ Book Processing**: Fully functional with advanced OCR capabilities  
**✅ Paper Processing**: Complete interactive daemon with 3-step UX workflow  
**✅ Zotero Integration**: Enhanced workflow for attaching PDFs to existing items  
**🤖 AI Integration**: Ollama fallback configured for paper processing

For detailed development status, technical architecture, and upcoming features, see the [Implementation Plan](implementation-plan.md).

## 🚀 Quick Start: Process Scanned Papers

**Want to scan and process academic papers?**

1. **Start the daemon:**
   - **Windows**: Double-click `scripts/start_scanner_daemon_restart.vbs` (recommended before scanning session)
   - **Linux/WSL**: `python scripts/paper_processor_daemon.py`

2. **Scan your papers** to the configured scanner folder (see `config.conf: scanner_papers_dir`)
   - Use any scanner that saves PDFs
   - Or drag-drop PDFs manually to the folder

3. **Review each paper** in the interactive menu:
   - Approve extracted metadata
   - Edit if needed
   - Search local Zotero database
   - Skip non-academic documents

4. **Stop when done:** Press Ctrl+C in the terminal

On Windows, the daemon starts its own SumatraPDF window beside the terminal (left) once; later papers reuse that window without stealing focus. See [docs/CONFIGURATION.md](docs/CONFIGURATION.md) for details and the optional `[PDF_VIEWER] sumatra_exe` setting.

**Setup for Epson Scanner:**
1. **Before scanning**: Run `scripts/start_scanner_daemon_restart.vbs` to start/restart the daemon
2. In Epson Capture Pro, set Send → Destination → **Do Nothing** (no Application). Save the PDF to the watch folder only; the running daemon picks it up via the folder watcher
3. **Stop when done**: Press Ctrl+C in the daemon terminal

**Optimal Epson Scanner Settings for OCR Quality:**
- **Text Enhancement**: OFF (better OCR results when disabled)
- **Portrait Mode**: 400 dpi (single-page scans)
- **Landscape Mode**: 600 dpi (two-up scans that will be split later)
- **Note**: GPU acceleration is not currently used for scanner OCR processing     

**Startup Time:**
- **First scan of day**: ~60 seconds (GROBID startup + Python imports)
- **Subsequent scans**: ~5 seconds (Grobid already running)

**Features:**
- ✅ **GROBID Integration** - Advanced academic paper metadata extraction
- ✅ **Remote GROBID Support** - Use GROBID running on another machine (distributed processing)
- ✅ **Smart Author Extraction** - Processes only first 2 pages to avoid citation pollution
- ✅ **Document Type Detection** - Automatically identifies journal articles, books, conferences, etc.
- ✅ **Enhanced Metadata** - Extracts keywords, publisher, volume, issue, pages, language
- ✅ **Daemon Locking** - Prevents multiple daemon instances (local and remote checking)
- ✅ Interactive review and approval with 3-step workflow
- ✅ Local Zotero database search with enhanced UX
- ✅ Safer author recognition in UI (weak name-token matches are shown as unconfirmed suggestions)
- ✅ Metadata fallback search when author-only lookup fails (DOI/URL/title/year), improving recall for older items without DOI
- ✅ Deterministic create-item dispatch (prevents silent skip to next scan when user chooses create)
- ✅ Metadata comparison and field-by-field merging
- ✅ **Online enrichment (auto)** - When you pick an existing Zotero item, the daemon auto-runs online search and shows an Enrichment Review page (auto-accept applies fill-only updates by default; manual-review supports explicit choices)
- ✅ Duplicate detection and conflict resolution
- ✅ Smart filename generation
- ✅ Manual processing option for ambiguous cases

[Detailed scanner setup →](SCANNER_SETUP.md)

## GitHub SSH Setup (optional)

Global GitHub SSH setup is managed centrally in the `Ackerstr` repo, not in `research-tools`.

Use the scripts in `Ackerstr/scripts`:

- Windows: `pwsh -ExecutionPolicy Bypass -File .\scripts\setup-git-ssh.ps1`
- WSL: `bash ./scripts/setup-git-ssh-wsl.sh`

---

## Overview

Research-Tools provides two main workflows:

- **Book Processing** - Extract ISBNs from photos and add to Zotero with rich metadata
- **Paper Processing** - Scan academic papers and integrate with Zotero with interactive workflow

## Quick Start

```bash
# Activate conda environment
conda activate research-tools

# Process books
python scripts/find_isbn_from_photos.py
python scripts/add_or_remove_books_zotero.py

# Process papers (see Quick Start section above for interactive daemon)
python scripts/paper_processor_daemon.py
```

## Book Processing (Working)

### What It Does
- Extracts ISBNs from book photos using barcode detection and OCR
- Looks up rich metadata from multiple international sources
- Adds books to your Zotero library with smart tag management
- Handles duplicates and provides interactive decision making

### Workflow
1. **Take Photos** - Focus on ISBN/barcode area with good lighting
2. **Transfer Photos** - Use your photo transfer script to move to `/mnt/i/FraMobil/Camera/Books/`
3. **Process Photos** - Run `python scripts/find_isbn_from_photos.py`
4. **Add to Zotero** - Run `python scripts/add_or_remove_books_zotero.py`

### Features
- **Smart Image Processing** with Intel GPU optimization
- **ISBN Pattern Recognition** with enhanced regex patterns
- **Barcode Detection** using pyzbar (95% success rate)
- **OCR Processing** with multiple preprocessing strategies
- **International Metadata Sources** (OpenLibrary, Google Books, Norwegian National Library)
- **Zotero Integration** with multi-digit input system
- **Smart Tag Management** with configurable tag groups

### Success Metrics
- **Barcode detection**: 0.6 seconds (early exit)
- **OCR detection**: 60-120 seconds (multiple strategies)
- **Success rate**: 100% in recent tests
- **Intel GPU**: Acceleration enabled and working

## Paper Processing (Working)

### What It Does
- **GROBID Integration** - Advanced academic paper metadata extraction using GROBID
- **Smart Processing** - Extracts metadata from first 2 pages only (configurable)
- **Document Type Detection** - Automatically identifies journal articles, books, conferences, theses, etc.
- **Enhanced Metadata** - Extracts keywords, publisher, volume, issue, pages, language, conference info
- **Fallback Processing** - Uses the configured Ollama model when GROBID is unavailable
- Look up complete metadata from academic databases (CrossRef, arXiv)
- Add papers to Zotero with proper file linking and organization
- **Enhanced 3-step workflow** for attaching PDFs to existing Zotero items

### Enhanced 3-Step UX Workflow
When a Zotero match is found, users get a sophisticated 3-step process:

#### Step 1: Metadata Comparison
- Side-by-side comparison of extracted vs Zotero metadata
- 6 user options including manual processing and creating new items
- Field-by-field merging capability

#### Step 2: Tags Comparison  
- Integration with existing interactive tag system
- Tag groups, online tags, and custom tag management

#### Step 3: Filename Editing
- Filename preview and editing before processing
- Choose between Zotero-based or OCR-based filename
- Type a filename directly at the first prompt (or at the source-choice prompt) to use it as the terminal-edit default
- Terminal editing for full control
- Automatic validation and sanitization

#### Step 4: PDF Attachment
- Uses the PDF already preprocessed at the start of the scan (split/trim/border)
- Conflict resolution with filename editing (when file exists)
- Smart filename generation and duplicate handling
- Complete file management and cleanup

### PDF Preprocessing (runs first)
- Runs immediately after document-separator check, **before** metadata extraction
- Landscape/two-up split, optional trim, optional border removal, PDF PREVIEW menu
- Ensures GROBID and DOI lookup read the corrected first page (e.g. right-hand page of a journal spread)

### Enrichment behavior (existing items)
- After selecting an existing Zotero item, the daemon automatically:
  - Searches online (CrossRef/arXiv/etc.), evaluates with a match policy
  - Shows an **ENRICHMENT REVIEW** page before proceeding
    - Auto-accept: defaults to apply after timeout (or Enter)
    - Manual review: defaults to skip after timeout; allows applying all or selecting fields (including explicit overwrites)

Configuration: [`config.conf [ENRICHMENT]`](docs/CONFIGURATION.md#enrichment) controls thresholds, weights, and field policy for what can be auto-filled vs manual.

#### Document types and DOI lookup
- **Type aliases:** Source labels such as `journal-article`, `article-journal`, and `journal_article` are mapped to Zotero `itemType` values through [`document_types.conf`](document_types.conf). The mapping is applied during enrichment scoring and planning, metadata merging, and Zotero item creation or updates. Equivalent aliases do not create a false conflict; configured partial matches contribute a score of `0.3`.
- **DOI provenance:** Only a DOI from an online API result (`doi_source: online`) or an existing Zotero item (`doi_source: zotero`) triggers a direct DOI lookup. A GROBID-extracted DOI is retained, but does not drive direct lookup because OCR errors can produce an incorrect identifier; title and author searches can still run.
- **Customization:** See [Document type mappings](docs/CONFIGURATION.md#document-type-mappings) before adding aliases or partial matches. Restart the daemon after changing `document_types.conf`.

### PDF Splitting Notes
- Two-up splits use content-based gutter detection with an outer-edge fallback for skewed scans
- Splits preserve original PDF compression by clipping pages instead of rasterizing
- Mixed orientation: only landscape pages are split; portrait pages (covers, chapter starts) are copied through unchanged

### Current Status
✅ **Paper processing is fully implemented and working!** The interactive daemon provides a complete workflow for processing scanned academic papers with enhanced Zotero integration.

### Scaffold (available now)
To preview the future workflow shape without changing current behavior, a minimal scaffold exists:

```bash
# Extract identifiers from the first page of a scanned PDF (heuristic)
python scripts/process_scanned_papers.py /path/to/paper.pdf

# Optional: use the Ollama stub (same output structure, placeholder source)
python scripts/process_scanned_papers.py /path/to/paper.pdf --ollama
```

Notes:
- First-page text extraction uses PyPDF2 if installed; otherwise it returns an empty string.
- Identifier extraction uses a lightweight heuristic today and will be replaced by Ollama-based extraction in Phase 4.

## Helper Scripts

### Searchable text layer (`add_text_layer.py`)

Use this for image-only or mixed PDFs that need a searchable Tesseract layer. Original page images stay; the default output is a sibling `{stem}_ocr.pdf` (never overwrites the source).

```bash
# conda research-tools / research-tools-win, or .venv-win with ocrmypdf, tesseract, and gs on PATH
python scripts/add_text_layer.py INPUT.pdf
python scripts/add_text_layer.py INPUT.pdf --pages 1-3 --txt
python scripts/add_text_layer.py INPUT.pdf --redo-ocr
python scripts/add_text_layer.py INPUT.pdf --force-ocr
python scripts/add_text_layer.py INPUT.pdf --clean   # unpaper; WSL research-tools if win-64 lacks it
```

Existing text: default `--skip-text` (OCR pages with no layer). `--redo-ocr` replaces OCR-looking text and cannot be combined with `--deskew` or `--clean` (ocrmypdf limitation); the CLI omits deskew for `--redo-ocr` unless you pass `--deskew`, which then errors. Use `--force-ocr` if you need deskew (it rasterizes every page). `--clean` is off by default (unpaper can help noisy photocopies and can also damage thin strokes); if you pass it and `unpaper` is missing, the command fails with a WSL/apt or conda hint.

Prefer whichever env already has `ocrmypdf`, `tesseract`, and `gs`. The wrapper sets `TESSDATA_PREFIX` from conda `share/tessdata` when that env var is missing (PowerShell often does not inherit conda-forge's `env_vars.d` JSON) and copies `configs/` from `Library/share/tessdata` when conda splits those trees. If `ocrmypdf` fails on import with `cannot import name '_ASCII_CHAR_INFO' from 'charset_normalizer.md'`, leftover pip `.pyd` files are shadowing conda's `charset-normalizer`: `pip uninstall charset-normalizer`, delete `md*.pyd` under site-packages, then `conda install -c conda-forge --force-reinstall charset-normalizer`. Do not use `ocr_pdf.py` for this job (it auto-rotates and silently falls back). `create_searchable_pdf.py` re-rasterizes pages.

## JSTOR Metadata Extraction (requires session cookies)

JSTOR pages are protected; you must supply your own browser cookies for the JSTOR client to fetch metadata/DOI:

1. In your browser (logged into JSTOR), copy the request as cURL for a JSTOR page (e.g., `stable/353415`).
2. Grab the entire `Cookie` header string (including HttpOnly entries) from that cURL.
3. Run the test or any script that uses `JSTORClient` with env vars:

```bash
export JSTOR_COOKIE_HEADER="name1=value1; name2=value2; ..."
export JSTOR_REFERER="https://www.jstor.org/stable/353415"   # optional override
python tests/Test_JSTOR_DOI_Extraction.py
```

Advanced: to override headers (e.g., sec-ch-ua), provide JSON:
```bash
export JSTOR_HEADERS_JSON='{"user-agent": "...", "sec-ch-ua": "..."}'
```

The test harness mirrors browser headers by default; only cookies are mandatory for access.

## Configuration

The system uses a two-tier configuration approach:

1. **`config.conf`** (public, on GitHub) - Default settings
2. **`config.personal.conf`** (private, NOT on GitHub) - Personal overrides

### Key Configuration Sections

#### TAG_GROUPS (for book processing)
```ini
[TAG_GROUPS]
group1 = Eero har,personal,owned
group2 = Eero hadde,gitt bort,donated
group3 = political behavior,party preference,voting
```

#### APIS (Zotero credentials)
```ini
[APIS]
zotero_api_key = your_api_key
zotero_library_id = your_library_id
zotero_library_type = user
```

## File Organization

### Data Structure
```
data/
├── books/          # 📚 Book processing results and logs
├── papers/         # 📄 Paper processing results and logs  
├── logs/           # 📝 Application logs (all scripts)
├── cache/          # 💾 Temporary cache files
├── output/         # 📤 Processed outputs
└── temp/           # 🗂️ Temporary processing files
```

### File Naming Conventions

#### Books
- Photos: `IMG_YYYYMMDD_HHMMSS.jpg`
- Processed: Moved to `done/` or `failed/` folders

#### Papers (Planned)
- Scanned: `scan_timestamp.pdf`
- Processed: `{author}_{year}_{title}.pdf`

## Technical Architecture

### Current Implementation
- **SmartIntegratedProcessorV3** - Advanced image processing with Intel GPU optimization
- **ISBNExtractor** - Enhanced ISBN pattern recognition
- **ZoteroProcessor** - Library integration with multi-digit input system
- **MetadataExtractor** - International metadata lookup

### Planned Enhancements
- **Ollama Integration** - AI-powered identifier extraction for papers
- **Academic Metadata APIs** - CrossRef, PubMed, arXiv, OpenAlex
- **Unified Metadata System** - Smart routing between books and papers
- **Hybrid Photo Processing** - Experimental document type classification

For detailed technical architecture and development phases, see the [Implementation Plan](implementation-plan.md).

## Development Status

### ✅ Completed
- Book processing with ISBN extraction
- Zotero integration with multi-digit input
- Intel GPU optimization
- CSV logging system
- Configuration management
- International metadata sources
- Ollama installation
- **Complete interactive paper processing workflow**
- **3-step UX flow for Zotero PDF attachment**
- **Enhanced metadata comparison and merging**
- **GROBID Integration** - Advanced academic paper metadata extraction
- **Smart Author Extraction** - Page-limited processing to avoid citation pollution
- **Document Type Detection** - Automatic classification of academic documents
- **Enhanced Metadata Extraction** - Keywords, publisher, volume, issue, pages, language
- **Path Utilities Refactoring** - Consolidated path handling, eliminated duplication, improved maintainability

### 🚧 In Progress
- Academic metadata APIs (Phase 4)
- Unified metadata system (Phase 2-3)

### 📋 Planned
- Hybrid photo processing (Phase 8)
- Advanced duplicate detection
- Performance optimizations (Phase 7)
- Local Zotero database integration (Phase 7)

## Troubleshooting

### Common Issues

1. **No ISBNs found**: Run image processing first to populate the log
2. **Configuration errors**: Check file paths and section names
3. **API errors**: Verify Zotero credentials in config files
4. **GPU issues**: Check Intel GPU drivers and OpenVINO installation

### Debug Mode

Enable debug output by setting environment variable:
```bash
export DEBUG=1
python scripts/add_or_remove_books_zotero.py
```

## Contributing

This project follows the coding standards defined in `programming_preferences.md`. Key principles:
- Use relative paths for all critical files
- All scripts must source a single config file
- Write robust, clear, and maintainable code
- Follow industry best practices for security and testing

## Library maintenance

One-off (and safely re-runnable) Zotero cleanup scripts:

- **Author name order** — fix old-import one-field names like `Brendon Swedlow` into `Swedlow, Brendon`. Scan → confirm → backup → Web API apply; second run is a no-op when the library is clean.

```bash
python scripts/fix_zotero_author_name_order.py          # scan only
python scripts/fix_zotero_author_name_order.py --review # approve, then optional apply
```

Full guide: [docs/fix_zotero_author_name_order.md](docs/fix_zotero_author_name_order.md)

## Documentation

- **[Implementation Plan](implementation-plan.md)** - Detailed technical roadmap and development phases
- **[Programming Preferences](programming_preferences.md)** - Coding standards and best practices
- **[Ollama Setup](docs/ollama-network-sharing.md)** - Ollama installation and configuration
- **[GPU Optimization](gpu-optimization-suggestions.md)** - Performance optimization options
- **[GROBID Setup](GROBID_SETUP.md)** - GROBID integration and configuration guide
- **[Path Utilities](scripts/PATH_UTILS_README.md)** - WSL/Windows path handling utilities documentation
- **[Fix Zotero author name order](docs/fix_zotero_author_name_order.md)** - One-field → Last, First cleanup with backup/revert

## License

MIT, see [LICENSE](LICENSE).

Note: several scripts use [PyMuPDF](https://pymupdf.readthedocs.io/), which is licensed under AGPL-3.0. If you distribute a program that combines this code with PyMuPDF, the AGPL terms apply to that combined program.

## Support

For detailed technical information, development status, and upcoming features, please refer to the [Implementation Plan](implementation-plan.md).