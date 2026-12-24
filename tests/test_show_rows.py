# Databricks cannot display an empty table: "Can not infer schema from an empty dataset". Run with:  pytest tests
import json
import os
import sys
from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("pyspark")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from utils.helpers import show_rows  # noqa: E402


def strict_display(frame):
    if not len(frame):
        raise ValueError("[CANNOT_INFER_EMPTY_SCHEMA] Can not infer schema from an empty dataset.")
    strict_display.shown.append(frame)


def test_an_empty_table_is_said_in_words_and_not_displayed(capsys):
    strict_display.shown = []
    show_rows(strict_display, pd.DataFrame({"town": []}), "No clusters.")
    assert strict_display.shown == [] and "No clusters." in capsys.readouterr().out


def test_a_table_with_rows_is_displayed_as_text():
    strict_display.shown = []
    show_rows(strict_display, pd.DataFrame({"mm": [1.5]}), "Nothing.")
    assert strict_display.shown[0]["mm"].tolist() == ["1.5"]


@pytest.mark.parametrize("number", ["45", "46", "47", "48"])
def test_the_rain_jobs_never_display_a_table_directly(number):
    (path,) = (ROOT / "jobs").glob(f"{number}_*.ipynb")
    code = "\n".join("".join(c["source"]) for c in json.loads(path.read_text(encoding="utf-8"))["cells"] if c["cell_type"] == "code")
    assert "display(" not in code and "show_rows(display," in code
