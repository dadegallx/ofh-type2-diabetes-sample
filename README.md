# Who has type 2 diabetes? A small sample on Our Future Health's NHS tables

> **Fake data only.** Every row here is made up. Table and column names come from Our Future Health's public release 14 data dictionary. No real participant data was used or seen. This is not clinical advice.

## The question

A researcher wants everyone in the cohort with type 2 diabetes. In the public data dictionary there is no GP diagnosis table, so the evidence is spread across sources that each use a different code system:

| Source | Code system | What it tells you |
| --- | --- | --- |
| Hospital stays (`nhse_eng_inpat`) | ICD-10, in up to 20 diagnosis columns | A diagnosis was recorded, on a date |
| Death records (`nhse_engwal_deaths`) | ICD-10, in up to 15 cause columns | Diabetes was mentioned on the death certificate |
| Prescriptions (`nhse_eng_primcare_meds`) | dm+d | A diabetes medicine was dispensed, in a given month |
| Questionnaire (`DIAG_ENDOCR_1_M`, `MEDICAT_DIAB_1_M`) | OFH answer codes | The person told us, on the day they answered |

This sample builds one table that pulls all of that together, and keeps a trail back to every source row.

## What it does

1. **Staging.** Turns the wide diagnosis columns into one row per code, and explodes the questionnaire's multi-select answers.
2. **Evidence.** Keeps the rows that match a published code list. Each row records its source table, field, row id, code system and code list version.
3. **Summary.** One row per person: first date seen, which sources agree, and a plain category such as "Recorded diagnosis" or "Medicine only: needs review".

Code lists are borrowed from [OpenCodelists](https://www.opencodelists.org/), pinned to a version. See [codelists/SOURCES.md](codelists/SOURCES.md). The full mapping is in [docs/source_to_target.md](docs/source_to_target.md).

## Edge cases it handles

Thirteen planted participants, one test each (`tests/test_pipeline.py`):

- A diagnosis hiding in the 7th diagnosis column, not the first
- Type 1 and type 2 codes on the same person (flagged as a conflict)
- A type 1 code alone (not counted)
- "Statins" ticked under the questionnaire's diabetes medication question (not counted, it isn't a diabetes drug)
- "Prefer not to answer" (not counted)
- Metformin only, with no diagnosis (kept, but marked as weak: it is also prescribed for other conditions)
- The same code in two hospital stays (two evidence rows, one source)
- Diabetes only on the death record

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install pyspark pandas pytest
python src/ofh_t2d/generate_fake_data.py   # writes data/fake/
python src/ofh_t2d/pipeline.py             # writes output/
pytest -q                                  # 15 tests
```

Example outputs are already in `output/`.

## What I left out, on purpose

- **The clinical definition.** Which codes count, and how much weight a self-report or a prescription deserves, is for clinicians and researchers. This is the plumbing that makes their definition repeatable and auditable.
- **Outpatients and A&E.** Outpatients is the same ICD-10 pattern, and A&E uses SNOMED CT. I left both out to keep the sample small.
- **Scale and security.** On the real platform this would run inside the TRE, with access controls, data quality checks and release versioning around it.

## The question I'd ask first

Does Our Future Health want to provide derived variables like this to researchers, or leave them to researchers on purpose and keep the release minimally processed? The answer changes what's worth building.
