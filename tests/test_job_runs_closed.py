"""Every way out of a job that records its run must close the run's row, or the app shows a run that never finished."""
import json
import re
from pathlib import Path

import pytest

JOBS = Path(__file__).resolve().parents[1] / "jobs"


def code(path):
    return "\n".join("".join(c["source"]) for c in json.loads(path.read_text(encoding="utf-8"))["cells"] if c["cell_type"] == "code")


RECORDING = sorted(p.name for p in JOBS.glob("*.ipynb") if re.search(r"^RUN = start_run\(", code(p), re.M))


def test_the_recording_jobs_are_found():
    assert "39_clip_nafra_to_areas.ipynb" in RECORDING


@pytest.mark.parametrize("name", RECORDING)
def test_the_run_is_closed_before_every_exit(name):
    text = code(JOBS / name)
    after = text[text.index("RUN = start_run("):]
    start = 0
    for m in re.finditer(r"dbutils\.notebook\.exit\(", after):
        assert "finish_run(" in after[start:m.start()], f"{name}: an exit leaves the run marked as running"
        start = m.end()
