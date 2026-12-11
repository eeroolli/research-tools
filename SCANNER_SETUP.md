# Epson Scanner Configuration Guide

## Overview

This guide explains how to configure your Epson scanner to automatically trigger the paper processing daemon when you scan documents.

---

## Prerequisites

- ✅ Epson Capture Pro installed on Windows
- ✅ Windows conda environment `research-tools-win` for the daemon and tests
- ✅ (Optional) WSL2 with research-tools repo and `research-tools` env for legacy workflows
- ✅ Paper processor daemon implemented (done)
- ✅ Batch/PowerShell launcher scripts created (done)
- ✅ **GROBID Integration** - Advanced academic paper metadata extraction
- ✅ **Docker** - For GROBID container (auto-started by daemon)

---



## Step 1: Choose runtime: Windows-native (recommended) vs WSL



### Windows-native workflow (recommended)

Run the daemon directly in Windows using the `research-tools-win` environment:

```powershell
conda activate research-tools-win
cd F:\prog\research-tools
python .\scripts\paper_processor_daemon.py --debug
```

You should see:

```
============================================================
Paper Processor Daemon Started
Watching: I:\FraScanner\papers
Publications: I:\publications
============================================================
```



### WSL workflow (legacy / optional)

If you still want to start the daemon from WSL, you can use:

```cmd
wsl bash -c "source ~/miniconda3/etc/profile.d/conda.sh && conda activate research-tools && python /mnt/f/prog/research-tools/scripts/start_paper_processor.py"
```

This activates the WSL `research-tools` environment and runs the legacy WSL launcher. Prefer the Windows-native workflow above for day-to-day use on a Windows workstation.

---



## Step 2: Configure Epson Capture Pro



### Scan Destination Settings

1. **Open Epson Capture Pro**
2. **Select Job/Profile** (or create new one for papers)
3. **Configure Destination:**
  **Save Location:**
   **File Naming Pattern:**
  - Use Epson's built-in variables for language, date, time, page count
  - Target format: `<LANG>_YYYYMMDD_HHMMSS_<PAGES>.pdf`
  - Examples:
    - `EN_20251011_143522_5.pdf`
    - `NO_20251011_143522_3.pdf`
    - `DE_20251011_143522_2.pdf`
   **If Epson doesn't support this pattern:**
  - Use any pattern that includes language prefix (EN_, NO_, DE_, SV_/SE_, DA_, FI_)
  - Daemon will detect files starting with these prefixes



### Post-Scan Action

The Save destination already writes PDFs into the watch folder; the **running** daemon picks them up via its folder watcher. Do **not** configure Epson to launch any daemon script after a scan.

1. **Go to:** Job Settings → **4. Send**
2. **Destination:** **Do Nothing** (or Folder/Save only — no Application / Run Program)
3. Start the daemon yourself before scanning with `scripts/start_scanner_daemon_restart.vbs`
4. **Save settings**

**If a second daemon terminal appears on scan:** Epson still has an Application destination pointing at a launcher. Set Send to Do Nothing and close the extra window.

---



## Step 3: Create Scanner Buttons/Profiles



### Button Configuration

Create separate jobs/profiles for each language and orientation:

**English Portrait:**

- Name: "Papers - English Portrait"
- Language prefix: EN_
- Scan settings:
  - Scan double-sided
  - Scan language: English
  - Remove empty pages (in case it is only one-sided scan)
- Save settings:
  - Filename pattern: Starts with `EN_`
  - PDF - Options - Language: English
  - Location: I:\FraScanner\papers\ (or what every you defined in config.conf)
- Index settings off
- Send Settings
  - Destination: **Do Nothing** (no Application / no post-scan program)

**English Landscape:**

- Name: "Papers - English Landscape"
- Description: To be used when there are two pages next to each other like in a book
- All the same settings as English Portait but add:
 Filename pattern: Starts with `EN_` and ends with `_double`

**Other Languages:**
You can create similar profiles for other languages (Norwegian, German, etc.):

- Each with: exactly same settings as the English ones, except: 
- Norwegian Portrait: Prefix `NO_`
- German Portrait: Prefix `DE_`
- Swedish Portrait: Prefix `SV_` (alias `SE_` also accepted; both map to ISO `sv`)
- Danish Portrait: Prefix `DA_`
- Finnish Portrait: Prefix `FI_`
- And so on...

---



## Step 4: Starting the Daemon Before Scanning



### Initial Startup

**Before you start scanning, do a full restart of the daemon:**

1. **Run the restart script:**
  ```
   F:\prog\research-tools\scripts\start_scanner_daemon_restart.vbs
  ```
  - This ensures a clean start
  - Stops any existing daemon instance
  - Starts fresh daemon process
  - Recommended: Run this when you begin your scanning session or if you have any problems.
2. **Verify daemon is running:**
  ```cmd
   cd /D F:\prog\research-tools
   python scripts\paper_processor_daemon.py --status
  ```
   You should see `running (PID ...)`. Activate `research-tools-win` first if it is not already active.

---



## Step 5: Test the Setup



### Test Sequence

1. **Start with restart (if not already running):**
  ```cmd
   F:\prog\research-tools\scripts\start_scanner_daemon_restart.vbs
  ```
2. **Scan a test document:**
  - Press your configured scanner button
  - Watch for:
    - PDF saved to I:\FraScanner\papers\
    - The already-running daemon reports the new scan in its terminal
    - No second daemon terminal opens
3. **Verify daemon is running:**
  ```cmd
   cd /D F:\prog\research-tools
   python scripts\paper_processor_daemon.py --status
  ```
4. **Check processing:**
  - Check daemon logs or terminal for activity
  - Should show: "New scan detected: EN_..."
  - Should process automatically
5. **Test second scan:**
  - Scan another document
  - The same daemon terminal remains open
  - The new PDF is processed automatically

---



## Workflow After Setup

```
┌─────────────────┐
│ Start Daemon    │
│ Run restart     │
│ script          │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Turn on         │
│ Scanner         │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Put the Paper   │
│ in Scanner      │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Open Epson      │
│ Capture Pro     │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Click Job       │
│ (Language/      │
│  Orientation)   │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Scan            │
│ Document        │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Save            │
│ Document        │
│ (to scanner     │
│  folder)        │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Running daemon │
│ watcher sees   │
│ new PDF        │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Terminal shows │
│ PDF Info       │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Make Choices   │
│ & Edit         │
│ Metadata       │
│ (see           │
│  PAPER_        │
│  PROCESSOR_    │
│  UX_FLOW.md)   │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Metadata       │
│ (tags etc)     │
│ Saved to       │
│ Zotero         │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ PDF Saved      │
│ to             │
│ Publications   │
│ Folder         │
│ (with new      │
│  name or not)  │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ PDF Linked     │
│ to Zotero      │
│ Item           │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ ✅ Done        │
│ Recycle Paper  │
│ Ready for Next │
└─────────────────┘
```

---



## Two-up (`_double`) scans and automatic splitting

You decide at the scanner whether a scan is split: the landscape profile ends the filename
with `_double` (for example `EN_20260312-130734_001_double.pdf`; a counter such as
`_double_2.pdf` also works). The daemon decides in this order:

1. `_double` in the file name: always split (fast 50/50).
2. No `_double`, but page 1 looks like a two-page spread: also split (fast 50/50).
3. Otherwise: no split.

Only landscape pages are cut; portrait pages in the same PDF are kept as they are.

- **When it happens**
  - At the **start** of processing a scan (after any document-separator check, **before** metadata extraction / GROBID / online search), the daemon runs a **PDF PREPROCESSING** phase.
  - The first pass uses the fast 50/50 geometric split without border removal. From **PDF PREVIEW**, choose **Improve border detection and split** when the pages need a content-aware split.
- **What you see in the terminal**
  - A `PDF PREPROCESSING` header appears near the beginning of processing (before GREP/GROBID).
  - For `_double` scans you should see:
    - `Auto-splitting due to '_double' filename...`
  - In the preprocessing preview menu, the `Current preprocessing` section shows:
    - `Split: ✓ Applied (50/50 geometric)` after the initial pass, or `Split: ✓ Applied (gutter detection)` after using **Improve border detection and split**.
- **When you adjust preprocessing from PDF PREVIEW**
  - Each change reruns the complete preprocessing from the original scan (border removal, split, trim), not from the already split or trimmed preview. This prevents repeated splitting or cumulative trimming.
  - The same rule applies in the second PDF PREVIEW, after PROPOSED ACTIONS.
  - A manual split is entered as the left-page percentage from `30` to `70` (for example, `52` means `52/48`).
  - Adding or dropping trimming, or dropping border removal, keeps an active manual split ratio.
- **How it is logged**
  - The CSV log at `data/logs/scanned_papers_log.csv` contains a `split` column:
    - `"yes"`  – split was attempted and succeeded.
    - `"failed"` – split was attempted but failed or was cancelled.
    - `"no"`   – no split was attempted (e.g., normal single-page scans).

This makes `_double` behavior predictable and lets you confirm splitting both from the
interactive UI and from the historical log.

## Multiple scans

The Epson printer has a document feeder. One can scan several documents at once IF they all use the same Epson Scan Pro job.  
In this case it is smart to use a document separator pages like F:\prog\ackerstr\scanner\separator_page_both.pdf, which will be recognized,
and replaced by a document split, so that each paper is saved on a separate PDF.

---



## Troubleshooting



### New daemon / conda windows open on every scan

**Cause:** Epson Send still has an Application destination pointing at a daemon launcher.

**Fix:**

1. Set Send → Destination → **Do Nothing** (remove any Application program)
2. Close extra daemon/conda windows
3. Keep one daemon started via `start_scanner_daemon_restart.vbs` before the session



### Restart VBS script doesn't run

**Test manually:**

```cmd
F:\prog\research-tools\scripts\start_scanner_daemon_restart.vbs
```



### Daemon doesn't start

**Check WSL:**

```cmd
wsl --list --verbose
```

Should show Ubuntu/Debian running.

**Test Python path:**

```cmd
wsl python --version
wsl which python
```

**Check file permissions:**

```cmd
wsl ls -la /mnt/f/prog/research-tools/scripts/start_paper_processor.py
```



### PDFs not detected

**Known issue:** watchdog doesn't work on DrvFS/Google Drive mounts.

**Fix:** Edit `scripts/paper_processor_daemon.py` line 449:

```python
# Change from:
from watchdog.observers import Observer

# To:
from watchdog.observers.polling import PollingObserver as Observer
```

**Alternative:** Use batch processing manually:

```cmd
wsl python /mnt/f/prog/research-tools/scripts/process_scanned_papers.py
```



### Daemon terminal stays open

**This is expected behavior** for now - you see processing activity in real-time.

**Future option:** Add `--background` flag to run silently.

**Current workaround:** Minimize the terminal window.

---



## Advanced Configuration



### Silent Mode (Future)

Add flag to start_paper_processor.py:

```python
parser.add_argument("--background", action="store_true")
```



### Auto-start Daemon on Windows Boot

Create Windows Task Scheduler task:

1. Trigger: At startup
2. Action: Run batch file
3. Settings: Run only if network available



### Multiple Scanner Destinations

Create different batch files for different workflows:

- `scripts/start_scanner_daemon_papers.bat` → papers workflow
- `scripts/start_scanner_daemon_books.bat` → books workflow
- `scripts/start_scanner_daemon_other.bat` → other documents

---



## File Locations Summary


| File                                | Windows Path                                                      | WSL Path                                                              |
| ----------------------------------- | ----------------------------------------------------------------- | --------------------------------------------------------------------- |
| Restart VBS launcher (manual start) | `F:\prog\research-tools\scripts\start_scanner_daemon_restart.vbs` | `/mnt/f/prog/research-tools/scripts/start_scanner_daemon_restart.vbs` |
| Python launcher                     | `F:\prog\research-tools\scripts\start_paper_processor.py`         | `/mnt/f/prog/research-tools/scripts/start_paper_processor.py`         |
| Daemon script                       | `F:\prog\research-tools\scripts\paper_processor_daemon.py`        | `/mnt/f/prog/research-tools/scripts/paper_processor_daemon.py`        |
| Scanner destination                 | `I:\FraScanner\papers\`                                           | `/mnt/i/FraScanner/papers/`                                           |
| Final PDFs                          | `G:\My Drive\publications\`                                       | `/mnt/g/My Drive/publications/`                                       |


---



## GROBID Configuration

The paper processor daemon uses **GROBID** (GeneRation Of BIbliographic Data) for advanced academic paper metadata extraction.

### Automatic Setup

- ✅ **Auto-start**: GROBID Docker container starts automatically when daemon launches (local GROBID only)
- ✅ **Auto-stop**: Container stops when daemon shuts down (configurable, local GROBID only)
- ✅ **Remote Support**: Can connect to GROBID running on another machine
- ✅ **Smart Processing**: Extracts metadata from first 2 pages only (prevents citation pollution)
- ✅ **Document Type Detection**: Automatically identifies journal articles, books, conferences, etc.



### Configuration Options

Edit `config.conf` to customize GROBID behavior:

```ini
[GROBID]
# GROBID server host (localhost or remote hostname/IP)
# For local GROBID: host = localhost
# For remote GROBID: host = p1
host = localhost
# GROBID server port (default is 8070)
port = 8070
# Automatically start GROBID Docker container if not running (only if host=localhost)
auto_start = true
# Stop GROBID container when daemon shuts down (if we started it, only if host=localhost)
auto_stop = true
# Docker container name for GROBID
container_name = grobid
# Maximum pages to process for metadata extraction (prevents extracting authors from references)
max_pages = 2
```



### Distributed Processing Setup

For distributed processing where GROBID runs on one machine (P1) and the daemon runs on another (blacktower):

**On P1 (GROBID server):**

1. Start GROBID Docker container:
  ```bash
   docker start grobid
   # Or create if needed:
   docker run -d --name grobid -p 8070:8070 lfoppiano/grobid:0.8.2
  ```
2. Ensure GROBID is accessible on port 8070 (check firewall if needed)

**On blacktower (daemon machine):**

1. Edit `config.personal.conf`:
  ```ini
   [GROBID]
   host = p1
   # Or use IP address: host = 192.168.1.100
   port = 8070
   auto_start = false
   auto_stop = false
  ```
2. Configure daemon lock checking (optional, prevents multiple daemons):
  ```ini
   [DAEMON]
   remote_check_host = p1
  ```
3. Start daemon - it will connect to remote GROBID automatically

**Daemon Locking:**

- Only one daemon should run at a time across all machines
- Local daemon checks prevent duplicate instances on same machine
- Remote daemon check (if configured) prevents conflicts when daemon is running on another machine
- If remote daemon is detected, startup will exit with clear error message



### GROBID Features

- **Smart Author Extraction** - Only processes first 2 pages to avoid extracting authors from references
- **Document Type Detection** - Identifies journal articles, books, conferences, theses, reports, preprints
- **Enhanced Metadata** - Extracts keywords, publisher, volume, issue, pages, language, conference info
- **Fallback Support** - Falls back to the configured Ollama model if GROBID is unavailable
- **Remote Access** - Can connect to GROBID on another machine over network



### Troubleshooting GROBID

If GROBID fails to start:

1. **Check Docker**: Ensure Docker is running on Windows (for local GROBID)
2. **Check Port**: Verify port 8070 is not in use
3. **Check Logs**: Run `docker logs grobid` to see container logs
4. **Manual Start**: `docker start grobid` to manually start container

If remote GROBID is unreachable:

1. **Test Connectivity**: `curl http://p1:8070/api/isalive` (should return "true")
2. **Check Firewall**: Ensure port 8070 is open on GROBID machine
3. **Check Network**: Verify machines can reach each other (ping, SSH)
4. **Check GROBID Status**: Ensure GROBID container is running on remote machine

---



## Testing Commands

**From Windows:**

```cmd
REM Start/restart daemon before scanning
F:\prog\research-tools\scripts\start_scanner_daemon_restart.vbs

REM Check daemon status
cd /D F:\prog\research-tools
python scripts\paper_processor_daemon.py --status

REM Stop daemon (or press Ctrl+C in its terminal)
python scripts\paper_processor_daemon.py --stop
```

**From WSL:**

```bash
# Start daemon manually
cd /mnt/f/prog/research-tools
python scripts/paper_processor_daemon.py

# Check if running
python scripts/paper_processor_daemon.py --status

# Stop daemon (or press Ctrl+C in its terminal)
python scripts/paper_processor_daemon.py --stop
```

---



## Next Steps

1. ✅ Configure Epson Capture Pro
2. ✅ Test with real scans
3. 🚧 Complete interactive workflow (next session)
4. 🚧 Add PollingObserver fix for file detection
5. 🚧 Fine-tune and optimize

---

**Questions?** Check SESSION_SUMMARY_2025-10-11.md for detailed implementation notes.