# research-tools

## Environment

Run repo commands in WSL with the conda env `research-tools` (`environment.yml`).
Each Bash call is a fresh shell and plain `conda activate` fails there, so use:

```bash
conda run --no-capture-output -n research-tools <command>
```

For several steps in one call: `eval "$(conda shell.bash hook)" && conda activate research-tools && ...`

- A Windows env (`research-tools-win` / `.venv-win`) also exists. Use it only where the README says so (e.g. `add_text_layer.py` OCR on Windows).
- GROBID and Ollama run on p1. Reach them over the network.

## Tests

- `pytest.ini` limits each test to 120 s (pytest-timeout) and collects only `tests/` (not `archive/`).
- `tests/conftest.py` points `publications_dir` at an empty temp folder for every test, so the tests do not need P:.
- Some tests call the real Ollama on p1 (`test_filename_length.py`, about 4 min). Never run two full suites in parallel: that froze BlackTower on 2026-12-01.
