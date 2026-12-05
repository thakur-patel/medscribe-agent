# Assumptions log

Every judgement call made by the overnight implementation agent. A person should read the "Needs a human" section first.

| ID | Workstream | Assumption | Why I assumed it | Risk if wrong | Who should confirm |
|---|---|---|---|---|---|
| A-W0-01 | W0 | The saved result folders are the truth; the old numbers in `docs/EVALUATION.md` (0.9395 / 0.9182 / 0.875 / 11.9 s) were removed. | No saved folder contains them, and re-scoring the saved C0 outputs reproduces the folder values exactly. | If an unsaved run produced them, that evidence is lost. | Whoever ran the first C0 benchmark |
| A-W0-02 | W0 | Copies of `summary.json` (and the C2 `comparison.json`) are committed under `docs/evidence/` because `eval/results/` is gitignored. | Rule 8 requires every number to be traceable to a folder a reader can open. | None for safety; adds a few small files. | Team |
| A-W0-03 | W0 | Zero semantic-verifier calls in saved C1 and C2 runs is by design: there were 0 `ambiguous` validation findings, and the verifier is called only for ambiguous ones. | Counted statuses in both `cases.jsonl` files. | If the ambiguity rules are too narrow, the verifier never helps. Revisit when the bigger dev set has ambiguous cases. | Team |
| A-W0-04 | W0 | The saved C1 run used `c1_extract@v2`, while `configs/models.yaml` now says v3. No saved run used v3. | Read `summary.json`. | W1 re-runs C1 with v3, so "before" numbers for C1 change. | Team |

## Needs a human

(Filled as the work proceeds.)

## W1 assumptions

| ID | Workstream | Assumption | Why I assumed it | Risk if wrong | Who should confirm |
|---|---|---|---|---|---|
| A-W1-01 | W1 | The 48 dev cases are agent-drafted and not clinically reviewed | Agents cannot give clinical review | Wrong expected values bias scores | Healthcare teammate |
| A-W1-02 | W1 | Baselines were run once, not 3 repeats | Deadline override | Differences between C0, C1, C2 may be noise | Team |
| A-W1-03 | W1 | Prometheus and Grafana are configured in compose but the stack was not brought up | Time | Dashboard may need tweaks | DevOps |
| A-W1-04 | W1 | Langfuse exporter skipped | Time cap | None for the demo | Team |
