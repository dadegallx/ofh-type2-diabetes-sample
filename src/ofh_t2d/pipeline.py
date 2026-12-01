"""Type 2 diabetes evidence, built in three layers with PySpark.

1. staging   : one tidy row per (participant, source, code, date).
               The wide DIAG_4_01..20 / S_COD_CODE_1..15 columns are unpivoted,
               and questionnaire multi-select arrays are exploded.
2. evidence  : rows that match a published code list, with full lineage:
               source table, source field, source row id, code system and
               code list version. Every output row can be traced back.
3. summary   : one row per participant: first date seen, which sources agree,
               and a plain-English evidence category.

The rules here are illustrative plumbing, not a clinical definition of
type 2 diabetes. That definition belongs to clinicians and researchers.
"""

from __future__ import annotations

import csv
from functools import reduce
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

ROOT = Path(__file__).resolve().parents[2]
CODELISTS = ROOT / "codelists"

# Code list versions, written onto every evidence row for auditability.
T2D_ICD10 = "reducehf/type-2-diabetes-icd10/53c432c4"
T1D_ICD10 = "reducehf/type-1-diabetes-icd10/6cd3a5f9"
DRUGS_DMD = "opensafely/diabetes-medicines-excluding-insulin/0d22ea56"
OFH_CODINGS = "ofh-codings-release-14"

# OFH codings file, release 14.
SELF_REPORT_T2D = [2]  # DIAG_ENDOCR_1_M: 2 = "Type 2 diabetes"
# MEDICAT_DIAB_1_M: non-insulin diabetes drug classes. Excludes 4 (Insulin),
# 8 (Statins, not a diabetes drug), 11 (Other) and negative "don't know" codes.
SELF_REPORT_DRUGS = [1, 2, 3, 5, 6, 7, 9, 10]

EVIDENCE_COLS = [
    "PID", "event_date", "date_precision", "source_table", "source_field",
    "source_row_id", "code", "code_system", "codelist", "evidence_type",
]


def _codes(file: str) -> list[str]:
    with open(CODELISTS / file) as f:
        return [r["code"] for r in csv.DictReader(f)]


def load_codelists() -> dict[str, list[str]]:
    return {
        "t2d": _codes("t2d_icd10.csv"),
        "t1d": _codes("t1d_icd10.csv"),
        "drugs": _codes("diabetes_drugs_non_insulin_dmd.csv"),
    }


# ---------- 1. staging ----------

def _unpivot(df: DataFrame, id_cols: list[str], prefix_cols: list[str], date_col: str) -> DataFrame:
    """Wide diagnosis columns -> one row per non-empty code."""
    stack = ", ".join(f"'{c}', `{c}`" for c in prefix_cols)
    return (
        df.select(*id_cols, date_col, F.expr(f"stack({len(prefix_cols)}, {stack}) as (source_field, code)"))
        .where(F.col("code").isNotNull() & (F.trim("code") != ""))
        .withColumn("code", F.upper(F.regexp_replace("code", r"[\.\s]", "")))
    )


def stg_inpat(inpat: DataFrame) -> DataFrame:
    cols = [c for c in inpat.columns if c.startswith("DIAG_4_")]
    return (
        _unpivot(inpat, ["ROW_ID", "PID"], cols, "ADMIDATE")
        .withColumn("event_date", F.to_date("ADMIDATE"))
        .withColumn("source_table", F.lit("nhse_eng_inpat"))
        .withColumn("date_precision", F.lit("day"))
        .drop("ADMIDATE")
    )


def stg_deaths(deaths: DataFrame) -> DataFrame:
    cols = [c for c in deaths.columns if c.startswith("S_COD_CODE_")]
    return (
        _unpivot(deaths, ["ROW_ID", "PID"], cols, "REG_DATE_OF_DEATH")
        .withColumn("event_date", F.to_date("REG_DATE_OF_DEATH"))
        .withColumn("source_table", F.lit("nhse_engwal_deaths"))
        .withColumn("date_precision", F.lit("day"))
        .drop("REG_DATE_OF_DEATH")
    )


def stg_meds(meds: DataFrame) -> DataFrame:
    return meds.select(
        "ROW_ID", "PID",
        F.lit("PrescribeddmdCode").alias("source_field"),
        F.col("PrescribeddmdCode").cast("string").alias("code"),
        F.to_date("ProcessingPeriodDate").alias("event_date"),
        F.lit("nhse_eng_primcare_meds").alias("source_table"),
        F.lit("month").alias("date_precision"),  # prescriptions are dated by month only
    )


def stg_questionnaire(q: DataFrame) -> DataFrame:
    def explode(field):
        return q.select(
            F.col("ID").alias("ROW_ID"), "PID",
            F.lit(field).alias("source_field"),
            F.explode(F.transform(F.from_json(field, "array<int>"), lambda x: x.cast("string"))).alias("code"),
            F.to_date("SUBMISSION_DATE").alias("event_date"),
            F.lit("questionnaire").alias("source_table"),
            F.lit("reported_on").alias("date_precision"),  # date answered, not date diagnosed
        )
    return explode("DIAG_ENDOCR_1_M").unionByName(explode("MEDICAT_DIAB_1_M"))


# ---------- 2. evidence ----------

def evidence(tables: dict[str, DataFrame], cl: dict[str, list[str]]) -> DataFrame:
    hosp = stg_inpat(tables["nhse_eng_inpat"]).unionByName(stg_deaths(tables["nhse_engwal_deaths"]))
    meds = stg_meds(tables["nhse_eng_primcare_meds"])
    q = stg_questionnaire(tables["questionnaire"])
    hosp, meds, q = (d.withColumnRenamed("ROW_ID", "source_row_id") for d in (hosp, meds, q))

    parts = [
        hosp.where(F.col("code").isin(cl["t2d"])).select(
            "*", F.lit("ICD-10").alias("code_system"), F.lit(T2D_ICD10).alias("codelist"),
            F.lit("recorded_diagnosis").alias("evidence_type")),
        hosp.where(F.col("code").isin(cl["t1d"])).select(
            "*", F.lit("ICD-10").alias("code_system"), F.lit(T1D_ICD10).alias("codelist"),
            F.lit("type1_code").alias("evidence_type")),
        meds.where(F.col("code").isin(cl["drugs"])).select(
            "*", F.lit("dm+d").alias("code_system"), F.lit(DRUGS_DMD).alias("codelist"),
            F.lit("dispensed_medicine").alias("evidence_type")),
        q.where((F.col("source_field") == "DIAG_ENDOCR_1_M") & F.col("code").isin([str(c) for c in SELF_REPORT_T2D])).select(
            "*", F.lit("OFH codings").alias("code_system"), F.lit(OFH_CODINGS).alias("codelist"),
            F.lit("self_reported_diagnosis").alias("evidence_type")),
        q.where((F.col("source_field") == "MEDICAT_DIAB_1_M") & F.col("code").isin([str(c) for c in SELF_REPORT_DRUGS])).select(
            "*", F.lit("OFH codings").alias("code_system"), F.lit(OFH_CODINGS).alias("codelist"),
            F.lit("self_reported_medicine").alias("evidence_type")),
    ]
    return reduce(DataFrame.unionByName, parts).select(*EVIDENCE_COLS)


# ---------- 3. summary ----------

def summary(ev: DataFrame) -> DataFrame:
    t2 = ev.where(F.col("evidence_type") != "type1_code")
    has = lambda t: F.max(F.when(F.col("evidence_type") == t, 1).otherwise(0)) == 1  # noqa: E731

    per_pid = t2.groupBy("PID").agg(
        F.min("event_date").alias("first_seen_date"),
        F.sort_array(F.collect_set("source_table")).alias("sources"),
        F.countDistinct("source_table").alias("n_sources"),
        has("recorded_diagnosis").alias("has_recorded_diagnosis"),
        has("self_reported_diagnosis").alias("has_self_report"),
        (has("dispensed_medicine") | has("self_reported_medicine")).alias("has_medicine"),
    )
    t1 = ev.where(F.col("evidence_type") == "type1_code").select("PID").distinct().withColumn("has_type1_code", F.lit(True))

    return (
        per_pid.join(t1, "PID", "left")
        .fillna({"has_type1_code": False})
        .withColumn(
            "evidence_category",
            F.when(F.col("has_type1_code") & F.col("has_recorded_diagnosis"), "Conflicting: type 1 and type 2 codes")
            .when(F.col("has_recorded_diagnosis"), "Recorded diagnosis (hospital or death record)")
            .when(F.col("has_self_report"), "Self-reported, no hospital or death record")
            .otherwise("Medicine only: needs review"),
        )
        .orderBy("PID")
    )


# ---------- run ----------

def read_fake(spark: SparkSession, folder: Path) -> dict[str, DataFrame]:
    names = ["nhse_eng_inpat", "nhse_engwal_deaths", "nhse_eng_primcare_meds", "questionnaire"]
    return {n: spark.read.csv(str(folder / f"{n}.csv"), header=True, inferSchema=False) for n in names}


def run(spark: SparkSession, data_dir: Path, out_dir: Path) -> tuple[DataFrame, DataFrame]:
    tables = read_fake(spark, data_dir)
    ev = evidence(tables, load_codelists()).orderBy("PID", "event_date", "source_table")
    sm = summary(ev)
    out_dir.mkdir(parents=True, exist_ok=True)
    ev.toPandas().to_csv(out_dir / "t2d_evidence.csv", index=False)
    sm.withColumn("sources", F.concat_ws(" + ", "sources")).toPandas().to_csv(out_dir / "t2d_summary.csv", index=False)
    return ev, sm


if __name__ == "__main__":
    spark = SparkSession.builder.master("local[2]").appName("ofh-t2d").getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    ev, sm = run(spark, ROOT / "data" / "fake", ROOT / "output")
    print(f"{ev.count()} evidence rows, {sm.count()} participants with any type 2 evidence")
    sm.groupBy("evidence_category").count().orderBy(F.desc("count")).show(truncate=False)
