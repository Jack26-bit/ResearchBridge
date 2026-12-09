# Controlled Experiment Kit (Docs 9.3)

This kit implements the two-condition controlled evaluation in `docs/ResearchBridge Documentation Pack.md` section 9.3:

- **Condition A (`ordinary_web`)**: coding agent with ordinary web search/fetch only.
- **Condition B (`researchbridge`)**: coding agent with the ResearchBridge MCP server.

## Contents

- `tasks.json` — standardized research-to-code task set.
- `rubric.md` — scoring rubric for factual accuracy, citation correctness, and decision quality.
- `record.py` — CLI to log runs, export blinded review packets, and summarize unblinded results.

## Blind-Review Protocol

1. **Assign anonymized run IDs**: `record.py log` generates a random 8-character `run_id` and stores the mapping (`run_id -> condition`) in `eval/experiment/results/runs.json`.
2. **Export blind packet**: `python -m eval.experiment.record export-blind` writes `eval/experiment/results/blind_packet.json` and `eval/experiment/results/blind_scores.csv` with `condition` and `agent_notes` stripped, in randomized order.
3. **Independent scoring**: Two reviewers independently score each `run_id` against `rubric.md` without knowing which condition produced it. Disagreements > 1 point on any 1–5 scale are resolved by a third reviewer or consensus discussion before unblinding.
4. **Unblind & aggregate**: `python -m eval.experiment.record summarize` joins `blind_scores.csv` back to `runs.json` and writes `eval/experiment/results/summary.md`.
