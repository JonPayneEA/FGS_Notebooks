# =============================================================================
# utils/data_sources.py
# One small table, data_sources, says what each build of the app's data came from and when it finished, so the app can say how old what it shows is.
# One row per source (source_key). A job writes its row when it has finished its write, through record_source(). Recording is best effort: a failure
# prints a warning and never fails the job, because a missing note is better than a lost build.
#
#   source_record     the row for one source, checked
#   record_source     write it (merge by source_key) from a notebook
#   nafra_snapshot    "NaFRA2 snapshot 2025-11-14" from the folder a job read
# =============================================================================

import re
from datetime import datetime, timezone

COLUMNS = ["source_key", "label", "table_name", "built_at", "source_detail", "refresh_days", "row_count", "job"]


def source_record(source_key, label, table_name, source_detail=None, refresh_days=None, row_count=None, job=None, built_at=None):
    """
    The row for one source. refresh_days is how often it should refresh (None for a source rebuilt by hand, which the app never marks overdue).
    built_at defaults to now, in UTC without a time zone, which is how every other table in the project stores times.
    """
    if not source_key or not re.fullmatch(r"[a-z0-9_]+", source_key):
        raise ValueError(f"source_key must be lower case letters, digits and underscores, not {source_key!r}")
    if refresh_days is not None and refresh_days <= 0:
        raise ValueError("refresh_days must be above zero, or None for a source rebuilt by hand")
    when = built_at or datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    return {"source_key": source_key, "label": label, "table_name": table_name, "built_at": when, "source_detail": source_detail,
            "refresh_days": None if refresh_days is None else float(refresh_days), "row_count": None if row_count is None else int(row_count), "job": job}


def nafra_snapshot(path):
    """
    A short name for the NaFRA2 folder a job read: .../SNAPSHOT_2025_11_14_rof_rivers_sea/ gives "NaFRA2 snapshot 2025-11-14", and a LATEST folder
    gives "NaFRA2 latest delivery". Anything else is returned as its last folder name, so the note is never blank.
    """
    last = [p for p in str(path).replace("\\", "/").split("/") if p][-1] if str(path).strip("/ ") else ""
    m = re.match(r"SNAPSHOT_(\d{4})_(\d{2})_(\d{2})", last)
    if m:
        return f"NaFRA2 snapshot {m.group(1)}-{m.group(2)}-{m.group(3)}"
    if last.upper().startswith("LATEST"):
        return "NaFRA2 latest delivery"
    return last or "unknown"


def record_source(spark, target, **fields):
    """Merge one row into the data_sources table (created on first use). Returns True when written, False when it could not be (and says why)."""
    try:
        from pyspark.sql.types import DoubleType, LongType, StringType, StructField, StructType, TimestampType
        r = source_record(**fields)
        schema = StructType([StructField("source_key", StringType()), StructField("label", StringType()), StructField("table_name", StringType()),
                             StructField("built_at", TimestampType()), StructField("source_detail", StringType()), StructField("refresh_days", DoubleType()),
                             StructField("row_count", LongType()), StructField("job", StringType())])
        df = spark.createDataFrame([tuple(r[c] for c in COLUMNS)], schema)
        if not spark.catalog.tableExists(target):
            df.write.format("delta").saveAsTable(target)
            spark.sql(f"COMMENT ON TABLE {target} IS 'What each build of the app data came from and when it finished: one row per source, written by the job that builds it. The app reads it for the data as of notes and the data health page. Open data.'")
        else:
            df.createOrReplaceTempView("_data_source_row")
            spark.sql(f"MERGE INTO {target} t USING _data_source_row s ON t.source_key = s.source_key WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *")
        print(f"Recorded {r['source_key']} in {target}: {r['source_detail'] or r['label']}.")
        return True
    except Exception as e:                    # never fail a build over its own note
        print(f"WARNING: could not record the data source note ({type(e).__name__}: {str(e)[:200]}). The build itself is unaffected.")
        return False
