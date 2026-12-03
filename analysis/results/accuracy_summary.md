# Parser and extractor accuracy

| Evaluation | Accuracy / score | Labeled rows or pairs |
|---|---:|---:|
| Salary minimum | 92.3% | 13 |
| Salary maximum | 92.3% | 13 |
| Salary currency | 92.3% | 13 |
| Salary period | 92.3% | 13 |
| Salary exact match (all four fields) | 92.3% | 13 |
| Salary rows used | 13 | — |
| Skills: all jobs | P 100.0%; R 95.6%; F1 97.7% | 30 rows; 68 job-skill pairs; 68 true pairs |
| Skills: tech sample | P 100.0%; R 96.8%; F1 98.4% | 20 rows; 63 job-skill pairs; 63 true pairs |
| Skills: other sample | P 100.0%; R 80.0%; F1 88.9% | 10 rows; 5 job-skill pairs; 5 true pairs |
| Skill rows used | 30 | — |
| False positives by skill | None | — |
| False negatives by skill | React (2); Apache Spark (1) | — |
| Other-skill coverage gap | 56.4% | 88 of 156 manually labeled skill mentions |

## Salary rows that did not match

| Sample ID | Raw text | Expected (min, max, currency, period) | Parser returned |
|---|---|---|---|
| salary_03 | $1000 per task | min=1000, max=1000, currency=USD, period=per_task | no salary |
