# Source-to-target mapping

Target: `t2d_evidence` (one row per piece of evidence), then `t2d_summary` (one row per participant).
Source table and field names are from the Our Future Health release 14 data dictionary.

| Source table | Source field(s) | Code system | Rule | Code list | Evidence type | Date used | Date precision |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `nhse_eng_inpat` (HES admitted patient care) | `DIAG_4_01` to `DIAG_4_20`, unpivoted | ICD-10 | Code in list, any diagnosis position | reducehf/type-2-diabetes-icd10/53c432c4 | recorded_diagnosis | `ADMIDATE` | day |
| `nhse_engwal_deaths` (ONS deaths) | `S_COD_CODE_1` to `S_COD_CODE_15`, unpivoted | ICD-10 | Code in list, any position on the certificate | reducehf/type-2-diabetes-icd10/53c432c4 | recorded_diagnosis | `REG_DATE_OF_DEATH` | day |
| `nhse_eng_inpat`, `nhse_engwal_deaths` | same as above | ICD-10 | Code in type 1 list: flagged, not counted | reducehf/type-1-diabetes-icd10/6cd3a5f9 | type1_code | as above | day |
| `nhse_eng_primcare_meds` (dispensed in primary care) | `PrescribeddmdCode` | dm+d | Code in list | opensafely/diabetes-medicines-excluding-insulin/0d22ea56 | dispensed_medicine | `ProcessingPeriodDate` | month |
| `questionnaire` | `DIAG_ENDOCR_1_M` (multi-select array, exploded) | OFH codings | Answer 2 = "Type 2 diabetes" | OFH codings, release 14 | self_reported_diagnosis | `SUBMISSION_DATE` | date answered, not date diagnosed |
| `questionnaire` | `MEDICAT_DIAB_1_M` (multi-select array, exploded) | OFH codings | Answers 1, 2, 3, 5, 6, 7, 9, 10. Excludes 4 Insulin, 8 Statins, 11 Other, negatives | OFH codings, release 14 | self_reported_medicine | `SUBMISSION_DATE` | date answered |

## Summary rules (illustrative, not clinical)

| Category | Rule |
| --- | --- |
| Conflicting: type 1 and type 2 codes | Has a recorded type 2 code and a type 1 code |
| Recorded diagnosis (hospital or death record) | Has a recorded type 2 code |
| Self-reported, no hospital or death record | Self-reported, no recorded code |
| Medicine only: needs review | Only medicine evidence. Metformin is also used for other conditions, so this alone is weak |

`first_seen_date` is the earliest date across all evidence. Note that the dates mean different things: an admission date, a month of dispensing, or the date someone answered a questionnaire.

## Lineage

Every evidence row keeps `source_table`, `source_field`, `source_row_id` and `codelist` (with version), so any number in the summary can be traced back to the exact source row and the exact code list that produced it.

## Not covered

- GP diagnosis records: not in the release 14 dictionary, which is the biggest gap for a condition mostly managed in primary care.
- Outpatient (`nhse_eng_outpat`) and A&E (`nhse_eng_ecds`, SNOMED CT): same pattern, left out to keep the sample small.
- Clinical review of any rule above.
