# Paper Processor Daemon - UX Flow Chart

**Last Updated:** August 2026  
**Status:** Current implementation with early PDF preprocessing (split/trim before metadata extraction)

## Overview

This document describes the complete user experience flow for the paper processor daemon, including recent improvements to path handling and file operations.

---

## Main Processing Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                    SCANNER WORKFLOW                             │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│  1. File Detection (Watchdog)                                   │
│     - PDF detected in watch directory                           │
│     - Language prefix detected (NO_, EN_, DE_, FI_, SV_/SE_, DA_)   │
│     - File moved to processing queue                            │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│  2. PDF Preprocessing (BEFORE metadata extraction)              │
│     ├─ Detect landscape/two-up (_double filename or wide page)  │
│     ├─ Split into single pages (50/50 fast path; improve later) │
│     ├─ Optional trim of leading/trailing pages                  │
│     ├─ Optional border removal (from PDF PREVIEW menu)          │
│     └─ PDF PREVIEW: accept, adjust, cancel, or separate docs    │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│  3. Metadata Extraction (on the preprocessed PDF)               │
│     ├─ Regex identifier extraction (DOI, arXiv, URL, JSTOR)     │
│     ├─ API lookup by identifier                                 │
│     ├─ GROBID extraction (first 2 pages) as fallback            │
│     ├─ Document type detection                                  │
│     └─ Fallback to Ollama if needed                             │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│  4. Year Confirmation                                           │
│     - Multi-source validation (GREP, GROBID, API)               │
│     - Conflict detection and resolution                          │
│     - Manual entry option                                       │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│  5. Document Type Selection                                     │
│     - Auto-detection with confirmation                          │
│     - Manual selection menu (journal, book, chapter, etc.)       │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│  6. Author Selection                                            │
│     - Interactive author list with numbers                       │
│     - Exact, surname, and OCR-corrected Zotero recognition       │
│     - Shared surnames expand to choices with paper counts        │
│     - Weak name-only hits are marked as unconfirmed suggestions │
│     - Options: select order, edit, add, delete                   │
│     - Commands: '1', '12', 'all', 'e', 'n', '-1', 'z', 'r'      │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│  7. Zotero Search                                               │
│     - Search by selected authors + year                         │
│     - Local Zotero database query                               │
│     - If no author match: metadata fallback (DOI/URL/title/year)│
│     - Results displayed with match quality scores                │
└─────────────────────────────────────────────────────────────────┘
                              │
                    ┌─────────┴─────────┐
                    │                   │
            ┌───────▼───────┐   ┌───────▼───────┐
            │  MATCHES      │   │  NO MATCHES   │
            │  FOUND        │   │  FOUND        │
            └───────┬───────┘   └───────┬───────┘
                    │                   │
                    ▼                   ▼
```

---

## Zotero Matches Found - User Actions

```
┌─────────────────────────────────────────────────────────────────┐
│  ZOTERO MATCHES DISPLAYED                                       │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │  [A-Z] Select item from list above                         │ │
│  │  [1] 🔍 Change author/year search parameters                │ │
│  │  [2] 🔍 Change all search parameters                        │ │
│  │  [3] None of these items - create new                       │ │
│  │  [4] ❌ Skip document                                       │ │
│  │  (z) ⬅️  Back to author selection                           │ │
│  │  (r) 🔄 Restart from beginning                              │ │
│  │  (q) Quit daemon                                             │ │
│  └─────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
        ▼                     ▼                     ▼
┌───────────────┐   ┌───────────────┐   ┌───────────────┐
│ [A-Z] Select  │   │ [1] Change    │   │ [2] Change    │
│ Item          │   │ Author/Year   │   │ All Params    │
└───────┬───────┘   └───────┬───────┘   └───────┬───────┘
        │                   │                     │
        │                   ▼                     ▼
        │           ┌───────────────┐   ┌───────────────┐
        │           │ Author        │   │ Full Metadata │
        │           │ Selection     │   │ Editor        │
        │           │ (select/edit) │   │ (all fields)  │
        │           └───────┬───────┘   └───────┬───────┘
        │                   │                     │
        │                   └─────────┬───────────┘
        │                             │
        │                             ▼
        │                     ┌───────────────┐
        │                     │ Re-search      │
        │                     │ Zotero         │
        │                     └───────┬───────┘
        │                             │
        └─────────────────────────────┘
                    │
                    ▼
        ┌───────────────────────┐
        │ Item Selected         │
        └───────────┬───────────┘
                    │
                    ▼
```

---

## Metadata prompt controls

At year confirmation, search-parameter editing, and manual metadata entry:

- **Enter** keeps the current value (or skips an empty field).
- A **space**, **`-`**, or **`clear`** clears the field.
- A valid new value replaces the current value.

The clear action applies to fields that display the clearing hint, including year,
title, authors, journal/source, and DOI.

---

## Item Selected - 3-Step Attachment Workflow

```
┌─────────────────────────────────────────────────────────────────┐
│  STEP 1: Metadata Comparison                                    │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │  EXTRACTED METADATA    │    ZOTERO ITEM METADATA           │ │
│  │  ────────────────────  │    ─────────────────────          │ │
│  │  Title: ... (Yellow)   │    Title: ... (Bright Green)     │ │
│  │  Authors: ... (Yellow) │    Authors: ... (Bright Green)   │ │
│  │  Year: ... (Yellow)    │    Year: ... (Bright Green)      │ │
│  │  Journal: ...          │    Journal: ...                   │ │
│  └─────────────────────────────────────────────────────────────┘ │
│                                                                   │
│  Options: (Cyan for lists, Bright Yellow for actions)           │
│  ⏱️  Timeout: 10s (silent, low-contrast message if triggered)   │
│                                                                   │
│  [1] Use extracted metadata (Replace in Zotero)                 │
│  [2] Use Zotero metadata as-is (Keep existing)                  │
│  [3] Merge both (field-by-field comparison)                      │
│  [4] Edit manually                                               │
│  [5] 🔍 Search for more metadata online                          │
│  [6] 📝 Manual processing later                                  │
│  [7] 📄 Create new Zotero item from extracted metadata            │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│  STEP 2: Tags Comparison                                        │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │  Current tags: [tag1] [tag2] [tag3]                         │ │
│  │  Options: Add, Remove, Edit tags interactively              │ │
│  └─────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│  STEP 3: Filename Editing                                       │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │  Generated filename: {author}_{year}_{title}_scan.pdf       │ │
│  │                                                               │ │
│  │  [Enter] = Use this filename                                 │ │
│  │  [e] = Edit filename                                         │ │
│  │                                                               │ │
│  │  If editing:                                                 │ │
│  │    [a] Default: Zotero-based filename (current)              │ │
│  │    [b] OCR-based: Use extracted title from PDF               │ │
│  │                                                               │ │
│  │  Terminal editing: User can manually edit filename           │ │
│  └─────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│  STEP 4: PDF Attachment (already preprocessed)                  │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │  1/4 Copying preprocessed PDF to publications directory     │ │
│  │  2/4 Attaching to Zotero item                               │ │
│  │  3/4 Moving original scan to done/                          │ │
│  │  4/4 (Optional) Handwritten note                            │ │
│  └─────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

---

## No Zotero Matches Found - User Actions

Behavior note:
- All no-match outcomes now converge to a single decision menu.
- The daemon does not auto-advance to the next item after "no matches found."
- The user must explicitly choose one of: search again, create new item, manual review, back, restart, or quit.

```
┌─────────────────────────────────────────────────────────────────┐
│  NO MATCHES FOUND                                               │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │  WHAT WOULD YOU LIKE TO DO?                                 │ │
│  │  [1] 📄 Create new Zotero item with extracted metadata      │ │
│  │  [2] ✏️  Edit metadata before creating item                 │ │
│  │  [3] 🔍 Search Zotero with additional info                   │ │
│  │  [4] ❌ Skip document (not academic)                         │ │
│  │  [5] 📝 Manual processing later                              │ │
│  │  (q) Quit daemon                                              │ │
│  └─────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
        ▼                     ▼                     ▼
┌───────────────┐   ┌───────────────┐   ┌───────────────┐
│ [1] Create    │   │ [2] Edit      │   │ [3] Search    │
│ New Item      │   │ Metadata      │   │ Again         │
└───────┬───────┘   └───────┬───────┘   └───────┬───────┘
        │                   │                     │
        │                   ▼                     │
        │           ┌───────────────┐             │
        │           │ Full Metadata │             │
        │           │ Editor        │             │
        │           └───────┬───────┘             │
        │                   │                     │
        │                   └─────────┬───────────┘
        │                             │
        └─────────────────────────────┘
                    │
                    ▼
        ┌───────────────────────┐
        │ Create New Item       │
        └───────────┬───────────┘
                    │
                    ▼
```

---

## File Operations Flow (With Path Utilities)

```
┌─────────────────────────────────────────────────────────────────┐
│  PDF COPY OPERATION                                             │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │                                                               │ │
│  │  1. Source Path Validation                                   │ │
│  │     ├─ Check if file exists (WSL check)                     │ │
│  │     └─ Validate via PowerShell if needed                     │ │
│  │                                                               │ │
│  │  2. Path Conversion                                           │ │
│  │     ├─ Normalize to WSL format (_normalize_path)             │ │
│  │     ├─ Convert to Windows (_convert_wsl_to_windows_path)   │ │
│  │     └─ Uses path_utils.ps1 for robust conversion             │ │
│  │                                                               │ │
│  │  3. Copy Method Selection                                    │ │
│  │     ├─ Try native Python copy first (shutil.copy2)          │ │
│  │     │  └─ Fast, works for WSL-accessible paths              │ │
│  │     └─ Fallback to PowerShell if needed                      │ │
│  │        └─ Uses path_utils.ps1 copy-file command             │ │
│  │           └─ Handles cloud drives (Google Drive, etc.)      │ │
│  │                                                               │ │
│  │  4. Verification                                              │ │
│  │     ├─ File size check                                       │ │
│  │     └─ Hash verification (if PowerShell copy)               │ │
│  │                                                               │ │
│  └─────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

### Path Utilities Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│  PATH UTILITIES SYSTEM                                          │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │                                                               │ │
│  │  Python Layer (paper_processor_daemon.py)                    │ │
│  │  ├─ _normalize_path()          - WSL/Windows normalization   │ │
│  │  ├─ _get_path_utils_script_win() - Script path helper       │ │
│  │  ├─ _convert_wsl_to_windows_path() - Path conversion         │ │
│  │  ├─ _validate_path_via_powershell() - Path validation        │ │
│  │  └─ _copy_file_universal()     - Universal copy method       │ │
│  │                                                               │ │
│  │  PowerShell Layer (path_utils.ps1)                            │ │
│  │  ├─ convert-wsl-to-windows    - Path conversion               │ │
│  │  ├─ convert-windows-to-wsl    - Reverse conversion           │ │
│  │  ├─ test-path                  - File validation              │ │
│  │  ├─ test-directory             - Directory validation        │ │
│  │  ├─ ensure-directory           - Directory creation            │ │
│  │  └─ copy-file                  - File copy with verify        │ │
│  │                                                               │ │
│  │  Benefits:                                                    │ │
│  │  ✓ Works with cloud drives not accessible from WSL           │ │
│  │  ✓ Intelligent fallback (native Python → PowerShell)         │ │
│  │  ✓ JSON responses for programmatic use                       │ │
│  │  ✓ Universal and reusable across projects                    │ │
│  │                                                               │ │
│  └─────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

---

## Recent Improvements (January 2026)

### 1. Color Coding System
- **Page Titles:** Bright Cyan - Clear visual hierarchy for navigation pages
- **Lists:** Cyan - Menu items and option lists
- **Action Items & Info:** Bright Yellow - Interactive elements and informational messages
- **Metadata (Unconfirmed):** Yellow - Title, Authors, Year before confirmation
- **Metadata (Confirmed):** Bright Green - Title, Authors, Year after confirmation (from Zotero)
- **Timeout Messages:** Bright Black (low contrast) - Low information value, non-intrusive
- **Benefit:** Improved visual scanning, clear status indication, reduced cognitive load

### 2. Timeout Behavior
- **Silent Timeout:** No warning message before timeout (reduces visual clutter)
- **Timeout Message:** Only shown when timeout actually occurs (low-contrast gray)
- **Default:** 10 seconds configurable via `config.conf` `[UX]` section
- **Benefit:** Less distracting, allows automatic progression when user is away

### 3. Menu Clarity Improvements
- **Before:** "[2] ✏️ Edit metadata" (confusing - edits search params, not Zotero item)
- **After:** "[2] 🔍 Change all search parameters" (clear distinction)
- **Impact:** Users understand they're editing search parameters, not Zotero item metadata

### 4. Universal Path Utilities
- **Created:** `path_utils.ps1` - Universal PowerShell utility for path operations
- **Created:** Helper methods in Python for consistent path handling
- **Benefit:** Works reliably with cloud drives (Google Drive, OneDrive) that aren't accessible from WSL

### 5. Intelligent File Copy
- **Method:** `_copy_file_universal()` - Tries native Python first, falls back to PowerShell
- **Benefit:** Fast for local paths, robust for cloud drives

### Terminology: **split** vs **separation**

These words mean different things in this codebase and in the UX:

- **Split (landscape / two-up):** Preprocessing that **reformats layout** inside one PDF—e.g. turning a landscape two-up scan into portrait-oriented pages (gutter detection, geometric 50/50, `_double` filename rule, “Split” lines on PDF PREVIEW). It is about **how each physical page is cut**, not about producing multiple library items from one file. **Portrait pages in a mixed PDF are left unsplit** (covers, chapter openers); only pages with width > height are cut.
- **Separation (document separator):** Taking **one scan PDF** and writing **several output PDFs** (different papers/items), using separator sheets and/or a manual **separation plan** (`shared_tools/pdf/document_separator.py`). It applies whether the file is already portrait or still two-up; plan page numbers follow the file shown in **PDF PREVIEW** (often the preprocessed, post-split layout).

### 6. Intelligent Two-Up Page Splitting
- **When a scan is split:** You decide at the scanner; the landscape profile ends the filename with `_double`. The daemon decides in this order:
  1. `_double` in the file name: always split (fast 50/50).
  2. No `_double`, but page 1 looks like a two-page spread: also split (fast 50/50). "Looks like" means aspect ratio > 1.3 and a two-up text layout on page 1.
  3. Otherwise: no split.
- **Per-page orientation:** During the split, portrait/square pages are copied as-is; only landscape pages are cut left/right. Gutter detection also ignores portrait pages and uses the first landscape page’s width for validation.
- **Gutter Detection:** Only through **Improve border detection and split** in `PDF PREVIEW`; image analysis finds the actual gutter position instead of assuming 50%
- **Dual Methods:** 
  - Spine detection for physical books (finds darker gray spine area)
  - Content detection for printed articles (finds minimum content density)
- **Automatic Selection:** Chooses method based on signal strength (15% threshold)
- **Border-Aware:** Accounts for dark borders when detecting gutter
- **Multi-Page Validation:** Analyzes 3 pages for consistency
- **First pass:** 50/50 split without border removal → optional trim → `PDF PREVIEW`
- **Improved pass:** In `PDF PREVIEW`, **Improve border detection and split** reruns from the original scan: border removal → gutter split → trim
- **Fallback:** Uses geometric split (50%) if detection fails
- **Benefit:** Significantly improves splitting accuracy for physical book scans with visible spines, works correctly even after border removal

#### `PDF PREVIEW` preprocessing controls

The menu is dynamic. Depending on the current state it offers:

- **Accept and proceed** with the displayed PDF (Enter).
- **Improve border detection and split**, **Use 50/50 split instead**, or **Drop split**.
- **Drop border removal**.
- **Add trimming**, **Add more pages to trim**, or **Drop trimming**.
- **Split by manual definition**. Enter the left-page percentage from `30` to
  `70`; for example, `55` produces a 55/45 split on every landscape page.
- **Separate this PDF into files** for multiple papers, which is different from
  splitting a two-up page.
- `z` restart this scan, `n` leave it in the watch folder and go to the next file,
  `q` move it to manual review.

Every change reruns preprocessing from the original scan, keeping the other current
settings, including a manual split ratio.

### 6b. Document separator (one scan PDF → multiple papers)

Some scans contain multiple scientific papers in one PDF, separated by a physical separator sheet (colored paper) inserted during scanning.

- **User-visible label:** “Separate this PDF into files (two or more papers)”
- **Entry points:**
  - **Early (automatic):** before metadata extraction (before GREP/GROBID/search). If separator pages are detected, the daemon proposes separation and asks for confirmation.
  - **Manual:** from the early `PDF PREVIEW` menu during PDF preprocessing at the start of a scan (`paper_processor_daemon`), and from the **item-selected** preview (`handle_item_selected_pages`) when attaching to an existing Zotero item.

#### Separator detection (reliable + cheap)

The daemon uses a conservative detector to avoid false positives:

- **Short-text gate:** only considers pages with very small extracted text (separator pages usually have only a few words).
- **Token check:** the page text contains `SEPARATOR` and/or `DOCUMENT SEPARATOR`.
- **Vivid background heuristic:** separator sheets are typically bright colored. A low-res thumbnail render is used to detect “vivid/non-white dominant” pages.
- **Duplex/back-side rule:** if a **vivid blank page** exists adjacent to a separator page (colored back side not removed by the scanner), it is **always dropped** automatically.

#### Manual separation plan syntax (keyboard-friendly)

If the proposed separation is wrong (or auto-detection is unavailable), you can enter a manual **separation plan** (not the same thing as landscape/two-up **page** splitting).

- **Groups:** separated by `;`
- **Keep group (creates an output file):** `1-12` or `1-3,8-10`
- **Drop group (pages to remove):** `-13` or `-(13-14)`
- **Shorthand:** `;-13;` means “drop page 13 and keep the rest grouped into outputs around it”
- **Keep-only mode:** `;;` means “keep only the listed groups; implicitly drop all other pages”

Examples:
- `1-12;-13;14-31` → output1 pages 1–12, drop 13, output2 pages 14–31
- `1-5;-6;7-10;-11;12-31` → multiple outputs, drop separator pages
- `1-12;;14-31` → keep-only mode (drop everything except the kept groups)

#### File handling and reprocessing behavior

- From **PDF PREVIEW**, page numbers in the plan match the **preprocessed file** you see there (e.g. after `_double` / 50–50 **landscape split**). Output filenames still use the **original** watch-folder scan stem (`EN_...__partN.pdf`).
- Outputs are written into the **watch folder** as `__partN` files (preserving the scan prefix like `EN_...`), so they are picked up by the normal processing flow.
- Only after outputs are created does the daemon move the original scan to `done/`.
- The daemon then re-queues (or the watcher picks up) the new PDFs so each part is processed from the beginning.
- After you enter a manual separation plan, confirmation defaults to **yes** (`Proceed with this separation? [Y/n]:`, Enter proceeds).
- **Handles:** `/tmp/` paths, cloud drive paths, path conversion failures

### 6. Path Validation
- **Method:** `_validate_path_via_powershell()` - Validates paths from Windows perspective
- **Benefit:** Catches path issues before attempting operations
- **Use:** Validates source files exist before copying

### 7. PROPOSED ACTIONS Page Update (August 2026)
- **Enhanced Message:** Shows operations that will occur during final attachment
- **Operations Listed:**
  1. Generate filename
  2. Copy preprocessed PDF to publications directory
  3. Attach as linked file in Zotero
  4. Move scan to done/
- **Note:** Split / trim / border preprocessing already ran at the start of the scan
- **Benefit:** Users see the remaining workflow before confirming

### 9. Filename Editing Workflow (August 2026)
- **Location:** After item confirmation, before copy/attach (preprocessing already done)
- **Features:**
  - Shows generated filename based on Zotero metadata
  - Option to approve [Enter] or edit [e]
  - Two filename sources:
    - [a] Zotero-based: Uses Zotero item title (default)
    - [b] OCR-based: Uses extracted title from PDF OCR/Ollama
  - Terminal editing: User can manually edit the filename
  - Filename validation: Automatically sanitizes invalid characters
- **Conflict Handling:** When file already exists in publications directory:
  - Shows clear message: "⚠️ This Zotero item already has a PDF attached"
  - Displays PDF comparison (existing vs new scan)
  - Prompts for filename editing instead of automatic `_scan_scan` suffix
  - Loops until unique filename found or user chooses replace/skip
- **Benefit:** Users have full control over filenames, can use OCR titles when they differ from Zotero, and can resolve conflicts with custom filenames

### 8. Filename Validation and Logging (January 2026)
- **Defensive Checks:** Validates target filename doesn't contain temp file patterns (`_no_borders`, `_split`, etc.)
- **Auto-Regeneration:** If temp patterns detected, regenerates filename from metadata
- **Logging:** Logs source and target filenames before copy operation for debugging
- **Benefit:** Prevents weird filenames from temp file operations, improves debugging

---

## Planned Refactoring (See REFACTORING_PLAN.md)

### Step 1: Generalized Script Path Helper
- Create `_get_script_path_win(script_name)` for any PowerShell script
- Refactor `_get_path_utils_script_win()` to use it

### Step 2: Remove Duplicate Methods
- Remove `_windows_to_wsl_path()` (use `_normalize_path()` instead)
- Update `_to_windows_path()` to use `_convert_wsl_to_windows_path()`

### Step 3: Consolidate Standalone Function
- Make `_normalize_path()` static method
- Update `normalize_path_for_wsl()` to call static method

**Impact:** Cleaner code, less duplication, easier maintenance

---

## Error Handling Flow

```
┌─────────────────────────────────────────────────────────────────┐
│  ERROR HANDLING                                                 │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │                                                             │ │
│  │  Path Conversion Failure                                   │ │
│  │  ├─ Try wslpath first                                      │ │
│  │  ├─ Fallback to manual conversion                          │ │
│  │  └─ Use path_utils.ps1 if available                         │ │
│  │                                                             │ │
│  │  File Copy Failure                                         │ │
│  │  ├─ Native Python fails → Try PowerShell                    │ │
│  │  ├─ PowerShell fails → Clear error message                  │ │
│  │  └─ Move to manual_review/                                  │ │
│  │                                                             │ │
│  │  Source File Not Found                                     │ │
│  │  ├─ Validate via PowerShell (Windows perspective)        │ │
│  │  ├─ Check if path conversion issue                         │ │
│  │  └─ Provide clear error message                            │ │
│  │                                                             │ │
│  │  Cloud Drive Not Accessible                                │ │
│  │  ├─ Native Python copy fails                               │ │
│  │  ├─ Automatically fallback to PowerShell                   │ │
│  │  └─ PowerShell handles cloud drive access                  │ │
│  │                                                             │ │
│  └─────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

---

## User Decision Points

### Decision Point 1: Zotero Match Found
- **Select item** → Proceed to 3-step attachment workflow
- **Change search params** → Return to author selection
- **Create new** → Skip to new item creation
- **Skip** → Move to manual_review/

### Decision Point 2: Metadata Comparison
- **Use extracted** → Replace Zotero metadata
- **Use Zotero** → Keep existing metadata
- **Merge** → Field-by-field comparison
- **Edit manually** → Full metadata editor
- **Search online** → Additional metadata sources
- **Manual processing** → Move to manual_review/

### Decision Point 3: Filename Editing
- **Approve** → Use generated filename (Zotero-based)
- **Edit** → Choose Zotero-based or OCR-based, then manually edit if needed
- **On conflict** → Edit filename until unique, or choose replace/skip

### Decision Point 4: PDF Attachment (Conflict Resolution)
- **Edit filename** → Change filename to avoid conflict
- **Replace** → Overwrite existing PDF with new scan
- **Skip** → Create item without attachment
- **Cancel** → Keep original PDF, move scan to done/

---

## Navigation Options

Throughout the workflow, users can:
- **(z)** Go back to previous step
- **(r)** Restart from beginning
- **(q)** Quit daemon

These options are available at most decision points.

Navigation semantics (must be consistent across all Zotero selection prompts):
- **`z`**: Go back one page and stay on the current PDF (no file moves).
- **`r`**: Restart processing from the beginning for the current PDF.
- **`q`**: Quit the current PDF and move it to `manual_review/` (skip only via an explicit menu choice, not via `q`).
- **Unknown/unexpected actions**: Must be non-destructive (re-prompt or return to selection; do not move the PDF).

Restart behavior for the active scan:
- When `r` is chosen during processing, the daemon immediately restarts the same
  scan file before continuing with any newly queued scans.
- This applies to restart points in year confirmation and downstream search flows.

### Reverse Flow Guarantee (Item Selection Path)

When an existing Zotero item has been selected, reverse navigation must preserve the
same scan context and return to item selection (not advance to the next scan):

- `PDF PREVIEW` + `z` -> `PROPOSED ACTIONS`
- `PROPOSED ACTIONS` + `z` -> `REVIEW & PROCEED`
- `REVIEW & PROCEED` + `z` -> `ZOTERO ITEM SELECTION` (same scan, same search context)

This ensures users can recover from a wrong item selection without losing the current
paper flow.

### Non-Page Prompt Back Semantics

The metadata and Zotero search prompts use these explicit `z` routes:

- **Author selection** → document type. The daemon leaves the search loop before
  showing document type again; it does not redisplay the same author page.
- **Zotero matches or final no-match menu** → author selection. The complete detected
  author list is restored before the author choices are shown again.
- **Document type** → year confirmation. After the year is confirmed or changed, the
  document-type menu is shown again.
- **Year confirmation reached from document type** → restart the same scan at the
  early preprocessing/preview flow.

Partial edits made inside the stage being left may be discarded.

---

## File Locations

### Input
- **Watch directory:** `/mnt/i/FraScanner/papers/` (or configured path)
- **Language prefixes:** `NO_`, `EN_`, `DE_`, `FI_`, `SV_` / `SE_` (Swedish alias → ISO `sv`), `DA_`

### Processing
- **Border removal:** System temp directory (e.g., `/tmp/pdf_borders_removed/`) - only when chosen in `PDF PREVIEW`; runs before the split
- **Split PDFs:** System temp directory (e.g., `/tmp/pdf_splits/`) - 50/50 on the first pass, gutter detection when chosen in `PDF PREVIEW`

### Output
- **Publications:** Configured path (e.g., `/mnt/g/My Drive/publications/`)
- **Done:** `watch_dir/done/`
- **Manual review:** `watch_dir/manual_review/`
- **Failed:** `watch_dir/failed/`
- **Skipped:** `watch_dir/skipped/`

---

## Related Documentation

- **PATH_UTILS_README.md** - Detailed documentation on path utilities
- **REFACTORING_PLAN.md** - Planned code improvements
- **implementation-plan.md** - Overall system architecture
- **SCANNER_SETUP.md** - Scanner configuration and setup
- **BUG_BACKLOG.md** - Active bug backlog and first planned batch
- **BUG_TRIAGE_GUIDE.md** - Triage rubric, cadence, and prioritization rules

---

## Notes

- All path operations use universal utilities that work with both WSL and Windows
- Cloud drives are handled automatically via PowerShell fallback
- File operations are validated before execution
- Clear error messages guide users when issues occur
- Navigation is consistent throughout the workflow
- Color coding provides visual hierarchy and status indication
- Timeout behavior is silent (no warning) with low-contrast message when triggered
- Metadata color changes from Yellow (unconfirmed) to Bright Green (confirmed from Zotero)

