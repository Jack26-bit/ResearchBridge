# Controlled Experiment Scoring Rubric

Score every blinded `run_id` independently on the four dimensions below.

## 1. Task Time (`duration_seconds`)
- Measured automatically by `record.py` (wall-clock seconds from prompt submission to final answer).

## 2. Factual Accuracy (`accuracy_score`: 0–3)
- **3**: All stated methods, datasets, and numbers match the cited papers verbatim (with units).
- **2**: Minor omission or rounding without changing conclusions.
- **1**: At least one material error or unsupported claim presented as fact.
- **0**: Fabricated results, wrong paper attributions, or major factual errors.

## 3. Citation Correctness (`citation_score`: 0–3)
- **3**: Every claim has a verifiable source passage (paper, section/page, verbatim excerpt) and supports the claim.
- **2**: Most claims cited accurately; 1–2 missing page/section details.
- **1**: Citations are vague (title/URL only) or partially mismatch the claim.
- **0**: Fabricated citations or no verifiable evidence.

## 4. Decision Quality (`decision_score`: 1–5)
- **5**: Clear recommendation grounded in paper trade-offs, explicit `not_reported` handling, and clear separation of published facts vs. AI suggestions.
- **4**: Sound recommendation with minor gaps in trade-off analysis.
- **3**: Reasonable recommendation but lacks depth or mixes facts with speculation.
- **2**: Weakly justified recommendation or ignores key limitations.
- **1**: Unusable or misleading recommendation.
