"""Generate FAKE data shaped like four Our Future Health tables.

Table and column names come from the public OFH release 14 data dictionary.
Every value is made up. No real participant data was used or seen.

Planted participants (P0001 to P0013) each test one edge case. They are
listed in EDGE_CASES so the tests and the README can refer to them.
Everyone else is random background noise.
"""

from __future__ import annotations

import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "data" / "fake"

# dm+d codes taken from the OpenSAFELY non-insulin diabetes list (see codelists/).
METFORMIN = ("42084911000001109", "Metformin 500mg tablets")
GLICLAZIDE = ("42082911000001100", "Gliclazide 80mg tablets")
SITAGLIPTIN = ("42089711000001108", "Sitagliptin 100mg tablets")
# Deliberately NOT a real dm+d code: stands in for any non-diabetes medicine.
OTHER_DRUG = ("999999999999999", "Not a diabetes medicine (placeholder)")

EDGE_CASES = {
    "P0001": "Hospital stay with E119 as the main diagnosis",
    "P0002": "E11 only in a secondary diagnosis position (DIAG_4_07)",
    "P0003": "Metformin prescriptions only, no diagnosis anywhere",
    "P0004": "Self-reported type 2 diabetes only",
    "P0005": "Both type 1 (E109) and type 2 (E119) hospital codes",
    "P0006": "Type 1 code only (E109): must not count as type 2",
    "P0007": "Self-report in 2022, hospital code in 2024: first seen = 2022",
    "P0008": "Ticked 'Statins' under diabetes medication: must not count",
    "P0009": "Type 2 diabetes only on the death record (E112)",
    "P0010": "Only a non-diabetes prescription: must not count",
    "P0011": "'Prefer not to answer' on the diagnosis question: must not count",
    "P0012": "Same E119 code in two hospital stays: counted once per source",
    "P0013": "Self-report, hospital code and prescriptions all agree",
}

N_DIAG = 20  # DIAG_4_01 .. DIAG_4_20 in nhse_eng_inpat
N_COD = 15  # S_COD_CODE_1 .. S_COD_CODE_15 in nhse_engwal_deaths


def _inpat_row(row_id, pid, admidate, codes: dict[int, str]):
    row = {"ROW_ID": row_id, "PID": pid, "ADMIDATE": admidate}
    for i in range(1, N_DIAG + 1):
        row[f"DIAG_4_{i:02d}"] = codes.get(i, "")
    return row


def _death_row(row_id, pid, dod, codes: dict[int, str]):
    row = {"ROW_ID": row_id, "PID": pid, "REG_DATE_OF_DEATH": dod}
    for i in range(1, N_COD + 1):
        row[f"S_COD_CODE_{i}"] = codes.get(i, "")
    return row


def _meds_row(row_id, pid, month, drug):
    return {
        "ROW_ID": row_id,
        "PID": pid,
        "ProcessingPeriodDate": month,
        "PrescribeddmdCode": drug[0],
        "PrescribedBNFName": drug[1],
    }


def _q_row(row_id, pid, version, submitted, diag, meds):
    return {
        "ID": row_id,
        "PID": pid,
        "QUESTIONNAIRE_VERSION": version,
        "SUBMISSION_DATE": submitted,
        "DIAG_ENDOCR_1_M": json.dumps(diag),
        "MEDICAT_DIAB_1_M": json.dumps(meds),
    }


def build(seed: int = 7, n_background: int = 300):
    rnd = random.Random(seed)
    inpat, deaths, meds, quest = [], [], [], []
    ids = {"i": 0, "d": 0, "m": 0, "q": 0}

    def nid(kind):
        ids[kind] += 1
        return f"{kind.upper()}{ids[kind]:06d}"

    # Planted edge cases. Everyone answers the questionnaire once.
    quest += [
        _q_row(nid("q"), "P0001", "v2", "2023-03-01", [-7], [-7]),
        _q_row(nid("q"), "P0002", "v2", "2023-04-11", [-7], [-7]),
        _q_row(nid("q"), "P0003", "v2.1", "2023-06-20", [-7], [-7]),
        _q_row(nid("q"), "P0004", "v2", "2023-01-15", [2], [-7]),
        _q_row(nid("q"), "P0005", "v2", "2023-02-02", [-1], [-1]),
        _q_row(nid("q"), "P0006", "v2", "2023-05-05", [1], [4]),
        _q_row(nid("q"), "P0007", "v2", "2022-12-01", [2], [5]),
        _q_row(nid("q"), "P0008", "v2", "2023-07-07", [-7], [8]),
        _q_row(nid("q"), "P0009", "v1", "2022-03-03", [-7], [-7]),
        _q_row(nid("q"), "P0010", "v2", "2023-08-08", [-7], [-7]),
        _q_row(nid("q"), "P0011", "v2", "2023-09-09", [-3], [-3]),
        _q_row(nid("q"), "P0012", "v2.2", "2024-01-10", [-7], [-7]),
        _q_row(nid("q"), "P0013", "v2", "2023-10-10", [2], [5, 9]),
    ]
    inpat += [
        _inpat_row(nid("i"), "P0001", "2024-02-10", {1: "E119"}),
        _inpat_row(nid("i"), "P0002", "2023-11-03", {1: "I10", 2: "J449", 7: "E11"}),
        _inpat_row(nid("i"), "P0005", "2021-06-01", {1: "E109"}),
        _inpat_row(nid("i"), "P0005", "2024-06-01", {1: "E119"}),
        _inpat_row(nid("i"), "P0006", "2022-09-09", {1: "E109"}),
        _inpat_row(nid("i"), "P0007", "2024-04-04", {1: "K359", 3: "E119"}),
        _inpat_row(nid("i"), "P0012", "2024-03-01", {1: "E119"}),
        _inpat_row(nid("i"), "P0012", "2024-09-01", {2: "E119"}),
        _inpat_row(nid("i"), "P0013", "2024-05-05", {1: "E116"}),
    ]
    meds += [
        _meds_row(nid("m"), "P0003", "2023-01-01", METFORMIN),
        _meds_row(nid("m"), "P0003", "2023-02-01", METFORMIN),
        _meds_row(nid("m"), "P0010", "2023-03-01", OTHER_DRUG),
        _meds_row(nid("m"), "P0013", "2023-09-01", METFORMIN),
        _meds_row(nid("m"), "P0013", "2023-09-01", GLICLAZIDE),
    ]
    deaths += [_death_row(nid("d"), "P0009", "2025-01-20", {1: "I219", 2: "E112"})]

    # Background participants: mostly nothing, some random diabetes evidence.
    for n in range(1, n_background + 1):
        pid = f"B{n:05d}"
        start = date(2021, 6, 1) + timedelta(days=rnd.randint(0, 900))
        has_t2d = rnd.random() < 0.08
        version = "v1" if start < date(2022, 11, 20) else rnd.choice(["v2", "v2.1", "v2.2"])
        diag = [2] if has_t2d and rnd.random() < 0.8 else [-7]
        q_meds = [5] if has_t2d and rnd.random() < 0.6 else [-7]
        quest.append(_q_row(nid("q"), pid, version, start.isoformat(), diag, q_meds))
        if has_t2d and rnd.random() < 0.4:
            adm = start + timedelta(days=rnd.randint(-400, 700))
            inpat.append(_inpat_row(nid("i"), pid, adm.isoformat(), {1: "I10", 2: rnd.choice(["E119", "E118", "E11"])}))
        if has_t2d and rnd.random() < 0.7:
            for k in range(rnd.randint(1, 4)):
                m = date(start.year, 1, 1) + timedelta(days=31 * k)
                meds.append(_meds_row(nid("m"), pid, m.replace(day=1).isoformat(), rnd.choice([METFORMIN, SITAGLIPTIN])))
        if not has_t2d and rnd.random() < 0.15:
            adm = start + timedelta(days=rnd.randint(0, 500))
            inpat.append(_inpat_row(nid("i"), pid, adm.isoformat(), {1: rnd.choice(["J189", "I10", "K359", "M545"])}))
        if rnd.random() < 0.2:
            meds.append(_meds_row(nid("m"), pid, date(start.year, 3, 1).isoformat(), OTHER_DRUG))

    return {
        "nhse_eng_inpat": inpat,
        "nhse_engwal_deaths": deaths,
        "nhse_eng_primcare_meds": meds,
        "questionnaire": quest,
    }


def write(tables, out: Path = OUT):
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        with open(out / f"{name}.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    write(build())
    print(f"Fake data written to {OUT}")
