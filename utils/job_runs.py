# =============================================================================
# utils/job_runs.py
# The long jobs (30, 33, 34, 35 and 39) take hours and can stop part way. A small table, job_runs, says when each run started, whether it finished and how it
# ended, so the app's Data health page can show a run that never finished. One row per run (run_id). A job writes a "running" row when it starts and updates it
# when it ends. A run that stops without ending stays "running", and the app calls it unfinished once it is older than the job normally takes.
# Recording is best effort: a failure prints a warning and never fails the job.
#
#   run_record     the row for one run, checked
#   start_run      write the "running" row; returns the run to pass to finish_run
#   finish_run     update the row with how it ended
# =============================================================================

import re
from datetime import datetime, timezone

COLUMNS = ["run_id", "job", "label", "started_at", "finished_at", "status", "duration_seconds", "row_count", "note"]
STATUSES = ("running", "succeeded", "failed")


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def run_record(job, label, status="running", started_at=None, finished_at=None, row_count=None, note=None, run_id=None):
    """
    The row for one run. job is the job number as text ("35"). duration_seconds is worked out from the two times when the run has ended.
    run_id defaults to job and start time, so two runs of one job never share one.
    """
    job = str(job)
    if not re.fullmatch(r"[0-9]{1,3}", job):
        raise ValueError(f"job must be the job number, not {job!r}")
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}, not {status!r}")
    started = started_at or _now()
    if status == "running":
        finished = None
    else:
        finished = finished_at or _now()
        if finished < started:
            raise ValueError("a run cannot finish before it starts")
    return {"run_id": run_id or f"{job}_{started:%Y%m%d%H%M%S}", "job": job, "label": label, "started_at": started, "finished_at": finished, "status": status,
            "duration_seconds": None if finished is None else int((finished - started).total_seconds()),
            "row_count": None if row_count is None else int(row_count), "note": None if note is None else str(note)[:500]}


def _write(spark, target, r):
    from pyspark.sql.types import LongType, StringType, StructField, StructType, TimestampType
    schema = StructType([StructField("run_id", StringType()), StructField("job", StringType()), StructField("label", StringType()), StructField("started_at", TimestampType()),
                         StructField("finished_at", TimestampType()), StructField("status", StringType()), StructField("duration_seconds", LongType()),
                         StructField("row_count", LongType()), StructField("note", StringType())])
    df = spark.createDataFrame([tuple(r[c] for c in COLUMNS)], schema)
    if not spark.catalog.tableExists(target):
        df.write.format("delta").saveAsTable(target)
        spark.sql(f"COMMENT ON TABLE {target} IS 'One row per run of the long pipeline jobs (30, 33, 34, 35, 39): when it started, whether it finished and how it ended. A run that stops without ending stays running. The app reads it for the data health page. Open data.'")
    else:
        df.createOrReplaceTempView("_job_run_row")
        spark.sql(f"MERGE INTO {target} t USING _job_run_row s ON t.run_id = s.run_id WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *")


def start_run(spark, target, job, label, record=True):
    """Write the "running" row. Returns the run (a dict) for finish_run. With record=False (a trial run that writes no tables) nothing is written."""
    run = run_record(job, label)
    run["recorded"] = False
    if not record:
        print(f"Trial run: job {job} is not recorded in {target}.")
        return run
    try:
        _write(spark, target, run)
        run["recorded"] = True
        print(f"Recorded the start of job {job} in {target} as {run['run_id']}.")
    except Exception as e:                    # never fail a build over its own note
        print(f"WARNING: could not record the start of the run ({type(e).__name__}: {str(e)[:200]}). The build itself is unaffected.")
    return run


def finish_run(spark, target, run, status, row_count=None, note=None):
    """Update the run's row with how it ended. Does nothing for a run that was not recorded. Returns True when written."""
    if not run or not run.get("recorded"):
        return False
    try:
        r = run_record(run["job"], run["label"], status=status, started_at=run["started_at"], row_count=row_count, note=note, run_id=run["run_id"])
        _write(spark, target, r)
        print(f"Recorded the end of job {run['job']} ({status}, {r['duration_seconds']} s).")
        return True
    except Exception as e:
        print(f"WARNING: could not record the end of the run ({type(e).__name__}: {str(e)[:200]}). The build itself is unaffected.")
        return False
