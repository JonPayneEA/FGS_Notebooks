from datetime import datetime, timedelta

import pytest

from utils import job_runs


def test_a_running_row_has_no_end_and_a_stable_id():
    r = job_runs.run_record("35", "Warning area exposure", started_at=datetime(2026, 12, 8, 9, 30, 5))
    assert r["status"] == "running" and r["finished_at"] is None and r["duration_seconds"] is None
    assert r["run_id"] == "35_20261208093005"


def test_an_ended_run_gets_its_duration():
    s = datetime(2026, 12, 8, 9, 0, 0)
    r = job_runs.run_record("39", "NaFRA2 clip", status="succeeded", started_at=s, finished_at=s + timedelta(hours=7, minutes=43), row_count=12345, note="ok")
    assert r["duration_seconds"] == 7 * 3600 + 43 * 60 and r["row_count"] == 12345


def test_bad_input_is_refused():
    with pytest.raises(ValueError):
        job_runs.run_record("abc", "x")
    with pytest.raises(ValueError):
        job_runs.run_record("35", "x", status="done")
    s = datetime(2026, 12, 8, 9, 0, 0)
    with pytest.raises(ValueError):
        job_runs.run_record("35", "x", status="failed", started_at=s, finished_at=s - timedelta(seconds=1))


def test_the_note_is_cut_to_a_sensible_length():
    assert len(job_runs.run_record("35", "x", note="n" * 900)["note"]) == 500


def test_a_trial_run_writes_nothing_and_finishing_it_does_nothing():
    class Boom:
        def __getattr__(self, name):
            raise AssertionError("the trial run must not touch spark")
    run = job_runs.start_run(Boom(), "t", "35", "x", record=False)
    assert run["recorded"] is False
    assert job_runs.finish_run(Boom(), "t", run, "succeeded") is False


def test_a_failure_to_record_never_raises():
    class NoSpark:
        class catalog:
            @staticmethod
            def tableExists(t):
                raise RuntimeError("no warehouse")

        def createDataFrame(self, *a, **k):
            raise RuntimeError("no warehouse")
    run = job_runs.start_run(NoSpark(), "t", "35", "x")
    assert run["recorded"] is False
    assert job_runs.finish_run(NoSpark(), "t", run, "failed") is False
