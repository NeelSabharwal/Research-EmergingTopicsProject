"""AC6.6: README sections."""

from pathlib import Path

TEXT = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8").lower()


def test_sections():
    for needle in [
        "## research question",
        "## key findings",
        "## install",
        "pixi",
        "python -m venv",
        "## run",
        "python main.py",
        "python -m src.fetch_pris",
        "python -m src.llm_extract --refresh",
        "## data sources",
        "cc by 4.0",
        "global energy monitor",
        "## repository layout",
        "## authors",
    ]:
        assert needle in TEXT, needle
