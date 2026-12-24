# Job 11 asks the flood warnings service again when it is slow. Runs the notebook's own fetch cell against a stand-in service.
# Run with:  pytest tests
import json
import os
import sys
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

pytest.importorskip("pyspark")
import requests  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import utils.helpers as helpers  # noqa: E402


class Reply:
    def __init__(self, status=200):
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        return {"items": [{"floodAreaID": "A"}]}


def fetch(monkeypatch, answers):
    """Run the fetch cell. `answers` are given in turn, the last one again and again. Returns (items, number of calls, the waits between them)."""
    calls, waits = [], []

    def get(url, headers=None, params=None, timeout=None):
        calls.append(timeout)
        a = answers[min(len(calls), len(answers)) - 1]
        if isinstance(a, Exception):
            raise a
        return a

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(helpers.time, "sleep", waits.append)
    with open(os.path.join(ROOT, "jobs", "11_flood_warnings_ingest.ipynb"), encoding="utf-8") as f:
        cells = ["".join(c["source"]) for c in json.load(f)["cells"] if c["cell_type"] == "code"]
    (cell,) = [c for c in cells if "STEP 1: Fetch flood warnings" in c and "items = data" in c]
    spark = SimpleNamespace(builder=SimpleNamespace(getOrCreate=lambda: None))
    g = {"requests": requests, "get_with_retry": helpers.get_with_retry, "datetime": datetime, "timezone": timezone, "API_URL": "x",
         "REQUEST_TIMEOUT": 30, "SparkSession": spark, "ensure_tables_exist": lambda s: None}
    try:
        exec(cell, g)
    finally:
        fetch.calls, fetch.waits = calls, waits
    return g["items"]


def test_a_slow_first_answer_is_asked_for_again(monkeypatch):
    assert len(fetch(monkeypatch, [requests.Timeout(), Reply()])) == 1
    assert len(fetch.calls) == 2


def test_a_server_error_is_asked_for_again(monkeypatch):
    assert len(fetch(monkeypatch, [Reply(504), requests.ConnectionError(), Reply()])) == 1
    assert len(fetch.calls) == 3


def test_a_service_that_stays_down_still_fails_and_inside_the_masters_five_minutes(monkeypatch):
    with pytest.raises(Exception, match="timed out"):
        fetch(monkeypatch, [requests.Timeout()])
    assert len(fetch.calls) == 4
    assert sum(fetch.calls) + sum(fetch.waits) < 200
    with pytest.raises(Exception, match="request failed"):
        fetch(monkeypatch, [Reply(503)])


def test_a_refusal_is_not_repeated(monkeypatch):
    with pytest.raises(Exception, match="request failed"):
        fetch(monkeypatch, [Reply(404)])
    assert len(fetch.calls) == 1
