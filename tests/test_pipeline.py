"""One test per planted edge case (see EDGE_CASES in generate_fake_data.py)."""

import sys
from datetime import date
from pathlib import Path

import pytest
from pyspark.sql import SparkSession

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ofh_t2d import generate_fake_data as gen  # noqa: E402
from ofh_t2d import pipeline as p  # noqa: E402


@pytest.fixture(scope="session")
def result(tmp_path_factory):
    spark = SparkSession.builder.master("local[1]").appName("tests").getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    data = tmp_path_factory.mktemp("fake")
    gen.write(gen.build(), data)
    ev, sm = p.run(spark, data, tmp_path_factory.mktemp("out"))
    ev_rows = [r.asDict() for r in ev.collect()]
    sm_rows = {r["PID"]: r.asDict() for r in sm.collect()}
    return ev_rows, sm_rows


def ev_for(result, pid):
    return [r for r in result[0] if r["PID"] == pid]


def cat(result, pid):
    row = result[1].get(pid)
    return row["evidence_category"] if row else None


def test_main_diagnosis(result):
    assert cat(result, "P0001") == "Recorded diagnosis (hospital or death record)"


def test_secondary_position_is_found(result):
    rows = ev_for(result, "P0002")
    assert [r["source_field"] for r in rows] == ["DIAG_4_07"]


def test_medicine_only_needs_review(result):
    assert cat(result, "P0003") == "Medicine only: needs review"


def test_self_report_only(result):
    assert cat(result, "P0004") == "Self-reported, no hospital or death record"


def test_type1_and_type2_conflict(result):
    assert cat(result, "P0005") == "Conflicting: type 1 and type 2 codes"


def test_type1_only_not_counted(result):
    assert cat(result, "P0006") is None


def test_first_seen_is_earliest_source(result):
    assert result[1]["P0007"]["first_seen_date"] == date(2022, 12, 1)
    assert result[1]["P0007"]["n_sources"] == 2


def test_statins_not_counted(result):
    assert cat(result, "P0008") is None


def test_death_record_only(result):
    rows = ev_for(result, "P0009")
    assert cat(result, "P0009") == "Recorded diagnosis (hospital or death record)"
    assert rows[0]["source_field"] == "S_COD_CODE_2"


def test_non_diabetes_drug_not_counted(result):
    assert cat(result, "P0010") is None


def test_prefer_not_to_answer_not_counted(result):
    assert cat(result, "P0011") is None


def test_repeat_admissions_one_source(result):
    assert len(ev_for(result, "P0012")) == 2  # both stays kept as evidence
    assert result[1]["P0012"]["n_sources"] == 1  # but one source
    assert result[1]["P0012"]["first_seen_date"] == date(2024, 3, 1)


def test_all_sources_agree(result):
    assert result[1]["P0013"]["n_sources"] == 3


def test_every_evidence_row_is_traceable(result):
    for r in result[0]:
        assert r["source_table"] and r["source_field"] and r["source_row_id"] and r["codelist"]


def test_prescription_dates_are_month_precision(result):
    assert {r["date_precision"] for r in result[0] if r["source_table"] == "nhse_eng_primcare_meds"} == {"month"}
