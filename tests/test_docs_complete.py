"""
The documents in docs/ must cover every job, table and outside source, each exactly once as a main entry.

This fails when a job or table is added and nobody writes it down. To fix a failure, add the missing entry to the
document the message names. Plain text checks: no Spark, no network, no extra packages.
"""
import re
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"

# Jobs and tables on the branch claude/cumbria-pilot. When it merges, the files and config.py cover them and these lists can go.
PILOT_JOBS = {"45", "46", "47", "48"}
PILOT_TABLES = {"radar_pictures", "radar_clusters", "radar_cluster_areas", "radar_grid_cells", "gauge_catchments", "gauge_catchment_cells",
                "catchment_rain_forecast", "catchment_rain_forecast_runs", "rain_map_forecast", "catchment_rain_observed", "rain_map_observed"}

# Every outside host the code names, and the PROVENANCE.md entry that describes it.
HOSTS = {
    "environment.data.gov.uk": "S03", "api.ffc-environment-agency.fgs.metoffice.gov.uk": "S01", "services1.arcgis.com": "S12",
    "members-api.parliament.uk": "S15", "ea-edubase-api-prod.azurewebsites.net": "S24", "weather.metoffice.gov.uk": "S28",
    "www.nomisweb.co.uk": "S17", "www.gov.uk": "S18", "directory.spineservices.nhs.uk": "S25",
}


def read(name):
    return (DOCS / name).read_text(encoding="utf-8")


def config_tables():
    return set(re.findall(r'^TBL_\w+\s*=\s*f"\{CATALOG\}\.\{\w+\}\.(\w+)"', (ROOT / "config.py").read_text(encoding="utf-8"), re.M))


def job_files():
    return {p.stem for p in (ROOT / "jobs").glob("[0-9][0-9]_*.ipynb")}


def diagrams():
    return [b for p in sorted(DOCS.glob("*.md")) for b in re.findall(r"```mermaid\n(.*?)\n```", p.read_text(encoding="utf-8"), re.S)]


def job_entries():
    """(number, notebook name) of each main entry: a table row that starts with the number in bold."""
    return re.findall(r"^\| \*\*(\d\d)\*\* `(\w+)` \|", read("DATA_FLOWS.md"), re.M)


def test_every_job_is_one_main_entry():
    names = Counter(name for _, name in job_entries())
    assert [n for n, k in names.items() if k > 1] == []
    assert sorted(job_files() - set(names)) == [], "add these jobs to DATA_FLOWS.md"
    extra = {name for name in set(names) - job_files() if name[:2] not in PILOT_JOBS}
    assert sorted(extra) == [], "DATA_FLOWS.md describes jobs that do not exist"
    assert PILOT_JOBS <= {num for num, _ in job_entries()}
    assert all(num == name[:2] for num, name in job_entries())


def test_every_job_is_in_a_data_flow_diagram():
    boxes = " ".join(re.findall(r'\["([^"]*)"\]:::job', "\n".join(re.findall(r"```mermaid\n(.*?)\n```", read("DATA_FLOWS.md"), re.S))))
    drawn = set(re.findall(r"\b(\d\d)\b", boxes))
    wanted = {name[:2] for name in job_files()} | PILOT_JOBS
    assert sorted(wanted - drawn) == [], "draw these jobs in DATA_FLOWS.md"


def test_every_table_is_one_main_entry():
    rows = Counter(re.findall(r"^\| `(\w+)` \|", read("TABLE_CATALOGUE.md"), re.M))
    assert [t for t, k in rows.items() if k > 1] == []
    assert len(config_tables()) > 60
    assert sorted(config_tables() - set(rows)) == [], "add these tables to TABLE_CATALOGUE.md"
    assert sorted(set(rows) - config_tables() - PILOT_TABLES) == [], "TABLE_CATALOGUE.md describes tables that config.py does not name"
    assert PILOT_TABLES <= set(rows)


def test_restricted_tables_are_marked_restricted():
    restricted = set(re.findall(r'^TBL_\w+\s*=\s*f"\{CATALOG\}\.\{RESTRICTED_SCHEMA\}\.(\w+)"', (ROOT / "config.py").read_text(encoding="utf-8"), re.M))
    for line in read("TABLE_CATALOGUE.md").splitlines():
        m = re.match(r"^\| `(\w+)` \|", line)
        if m:
            status = line.rstrip(" |").split("|")[-1].strip()
            assert status.startswith("Restricted" if m[1] in restricted else "Open"), m[1]


def test_every_outside_source_is_described():
    heads = re.findall(r"^### (S\d\d) ", read("PROVENANCE.md"), re.M)
    assert heads == [f"S{i:02d}" for i in range(1, len(heads) + 1)], "number the sources in order, each once"
    code = [ROOT / "config.py", *(ROOT / "jobs").glob("*.ipynb"), *(ROOT / "utils").glob("*.py")]
    named = {h.rstrip(".") for p in code for h in re.findall(r"https?://([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)", p.read_text(encoding="utf-8"))}
    assert sorted(named - set(HOSTS)) == [], "a new outside host: describe it in PROVENANCE.md and add it to HOSTS here"
    assert set(HOSTS.values()) <= set(heads)


@pytest.mark.parametrize("field", ["Publisher", "Licence", "Arrives", "What we do"])
def test_each_source_has_its_fields(field):
    for entry in re.split(r"^### ", read("PROVENANCE.md"), flags=re.M)[1:]:
        assert f"**{field}:**" in entry, entry.split("\n")[0]


def test_every_import_has_licence_and_verdict():
    rows = [line for line in read("DATA_IMPORTS.md").splitlines() if re.match(r"^\| \d+ \|", line)]
    assert len(rows) >= 40
    for line in rows:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        assert len(cells) == 9 and cells[4], line[:80]
        assert re.search(r"\*\*(Import now|Worth a trial|Later|No)\*\*", cells[8]), line[:80]
    ranks = sorted(int(line.split("|")[1]) for line in rows)
    assert ranks == list(range(1, len(rows) + 1))


def test_every_decision_has_a_source():
    rows = [line for line in read("DECISIONS.md").splitlines() if re.match(r"^\| D\d\d \|", line)]
    assert [line[2:5] for line in rows] == [f"D{i:02d}" for i in range(1, len(rows) + 1)]
    for line in rows:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        assert len(cells) == 8 and cells[7], line[:80]


def test_links_between_documents_work():
    for page in [*DOCS.glob("*.md"), ROOT / "README.md"]:
        for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", page.read_text(encoding="utf-8")):
            if not target.startswith("http"):
                assert (page.parent / target).exists(), f"{page.name} links to {target}"


def test_finding_numbers_quoted_elsewhere_exist():
    known = set(re.findall(r"\b([WFPS]\d{1,2})\b", read("REVIEW.md")))
    for page in ("START_HERE.md", "DATA_FLOWS.md", "PROVENANCE.md", "LIMITATIONS.md", "DECISIONS.md", "SCHEDULING.md", "SIMPLIFY.md"):
        quoted = set(re.findall(r"(?:REVIEW|[Ff]inding|[Ff]ault|fixes) (?:finding )?([WFP]\d{1,2})\b", read(page)))
        assert quoted <= known, f"{page}: {sorted(quoted - known)}"


def test_diagrams_are_small_enough_to_read():
    for block in diagrams():
        assert len(re.findall(r":::(?:src|job|open|restr|app)\b", block)) <= 25, block[:120]
