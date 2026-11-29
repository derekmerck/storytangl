from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path

import pytest

pytest.importorskip("sphinx")
# Third-party extensions named in docs/src/conf.py. A venv installed before one of
# them joined the dev group skips here instead of failing; `poetry install` fixes it.
# Only absence skips: an installed extension that fails to load still fails the build.
for _extension in ("myst_parser", "sphinx_markdown_builder", "sphinxcontrib.bibtex"):
    if find_spec(_extension) is None:
        pytest.skip(f"{_extension} not installed; run `poetry install`", allow_module_level=True)
from sphinx.cmd.build import build_main


DOCS_SOURCE = Path(__file__).resolve().parents[2] / "docs" / "src"


def test_sphinx_docs_build_html(tmp_path, monkeypatch) -> None:
    """Ensure the Sphinx configuration stays buildable."""
    monkeypatch.setenv("STORYTANGL_OFFLINE", "1")
    output_dir = tmp_path / "html"
    result = build_main(
        [
            "-b",
            "html",
            "-W",
            "--keep-going",
            "-n",
            str(DOCS_SOURCE),
            str(output_dir),
        ]
    )
    assert result == 0, "sphinx-build should exit cleanly"
    assert any(output_dir.iterdir()), "the html builder should emit files"
