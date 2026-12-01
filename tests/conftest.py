from __future__ import annotations

import sys
from pathlib import Path

import pytest


# Ensure repository root is on sys.path so imports like `shared_tools.*` work
# consistently across different pytest invocation styles/environments.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# `handle_item_selected_pages` and other CLI modules live under scripts/
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


from shared_tools.daemon.config_loader import SecureConfigLoader  # noqa: E402 (needs sys.path above)


@pytest.fixture(autouse=True)
def temp_publications_dir(tmp_path, monkeypatch):
    """Point PATHS.publications_dir at an empty temp folder for every test.

    PaperProcessorDaemon checks publications_dir on construction; without this
    the tests need P: mounted and briefly point at the real library.
    """
    publications = tmp_path / "publications"
    publications.mkdir(exist_ok=True)
    original_load = SecureConfigLoader.load_config

    def load_with_temp_publications(self, *args, **kwargs):
        config = original_load(self, *args, **kwargs)
        if not config.has_section("PATHS"):
            config.add_section("PATHS")
        config.set("PATHS", "publications_dir", str(publications))
        return config

    monkeypatch.setattr(SecureConfigLoader, "load_config", load_with_temp_publications)
    return publications
