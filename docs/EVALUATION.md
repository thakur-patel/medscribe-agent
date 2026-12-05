# MedScribe evaluation

How MedScribe is scored, what the golden cases are, and the saved results. For how the pipelines work, see [ARCHITECTURE.md](ARCHITECTURE.md). For setup, see the [README](../README.md).

> All data is synthetic. The golden cases are a development draft that still needs clinical review.

## Contents

- [Run an eval](#run-an-eval)
- [Metrics](#metrics)
- [How matching works (checker v2)](#how-matching-works-checker-v2)
- [Golden cases](#golden-cases)
- [Run provenance](#run-provenance)
- [Saved C0 baseline](#saved-c0-baseline-checker-v2)
- [C0, C1 and C2 comparison](#c0-c1-and-c2-comparison)

## Run an eval

```bash
uv run python -m eval.run --config eval/configs/c0.yaml
```

This runs every case in `eval/golden/dev/` and writes `eval/results/<timestamp>-c0/` with `cases.jsonl` (one record per case, including raw and final output), `summary.json` and `summary.md`. Failed runs score zero and are counted, never skipped.

Configs: `eval/configs/c0.yaml`, `c1.yaml` and `c2.yaml`. Real runs call OpenRouter and cost money (cents for the 10 dev cases). Run the offline test suite first.

To re-score a saved run with the current checkers (no model calls, so model outputs stay fixed):

```bash
uv run python -m eval.rescore eval/results/<run-folder>
```

To compare a C2 run with saved C0 and C1 runs:

```bash
uv run python -m eval.compare \
  --c0 eval/results/<saved-c0-run> \
  --c1 eval/results/<saved-c1-run> \
  --c2 eval/results/<new-c2-run>
```

The comparison writes `comparison.json` and `comparison.md` into the C2 run directory and rejects runs with different case IDs or splits.

## Metrics

| Metric | Meaning |
|---|---|
| `field_precision`, `field_recall` | Non-null predicted values vs expected values, excluding stated negatives. See "How matching works" below. |
| `negatives_recall`, `negatives_extra` | Stated negatives ("no known drug allergies", "no rash"). Recall covers the negatives the golden case expects. Extras are other negatives the model recorded; they are reported but not penalised, since golden cases do not list every negative. |
| `med_exact_recall`, `med_exact_precision` | A medication counts only if name, strength, dose, frequency and duration all match. |
| `missing_info_recall` | Of the fields that were never stated, how many came back null and flagged instead of filled. |
| `invented_rate_raw`, `invented_rate_final` | Share of non-null values with no evidence or with line IDs that do not exist. Raw is what the model wrote; final is after the post-check. |
| `speaker_violations_raw`, `speaker_violations_final` | Diagnosis or medication fields citing a patient line. |
| `cost_usd_*`, `latency_s_median`, `latency_s_p95` | Per case. Cost is OpenRouter's reported cost, or computed from the prices in `configs/models.yaml`. |

## How matching works (checker v2)

Fair on wording, strict on meaning. Every summary records its `checker_version`.

- **Everything is normalised first:** lower case, units (`500mg` = `500 mg`), number words (`forty-five` = `45`), plurals of days and tablets, and frequency synonyms (`TDS` = `three times a day`, `when you have fever` = `SOS`).
- **Medication name, strength, dose, frequency and duration, and patient details, must match exactly** after normalising. "Twice a day before food" is not a frequency of "twice a day".
- **Free-text items** (symptoms, history, findings, diagnosis, investigations, advice, follow-up, allergies, medication instructions) match when at least half the content words of the shorter value appear in the other. Content words skip filler words and are lightly stemmed (`breathlessness` = `breathless`).
- **Numbers and negation must agree.** "After 3 days" never matches "after 7 days", "BP 152/96" never matches "BP 128/82", and "no fever" never matches "fever".
- **Neighbouring sections count:** chief complaints and associated symptoms are one pool, and so are advice and follow-up.
- **Matching is one-to-one:** one predicted item can satisfy only one expected item.
- **Known leniency:** a short history of present illness matches a longer expected one if it is mostly contained in it.

## Golden cases

- `eval/golden/dev/seed_cases.jsonl`: 10 synthetic seed cases (4 routine visits, 2 with a dose or frequency never stated, a sound-alike drug, a patient-reported allergy, a patient asking for a drug the doctor does not give, a patient guessing a diagnosis the doctor does not confirm). They are a **draft that needs clinical review** by the team's healthcare member.
- `eval/golden/heldout/`: written by people only and never read during development. See its README.

## Run provenance

Every number below comes from a saved `summary.json`. The result folders in `eval/results/` are gitignored (they can be large), so a copy of each `summary.json` is committed under [`docs/evidence/<run folder>/`](evidence/). Run: `cd` to the repo and open the file named in the table.

| Run folder | Pipeline | Checker | Prompt | Models config | Cases |
|---|---|---|---|---|---:|
| `20261108-212040-c0` | C0 | v1 (original, as saved) | `c0_extract@v1` | v1 | 10 |
| `20261108-212040-c0-rescored-v2` | C0, same outputs re-scored | v2 | `c0_extract@v1` | v1 | 10 |
| `20261205-170852-c1` | C1 | v2 | `c1_extract@v2` | v4 | 10 |
| `20261205-171211-c2` | C2 | v2 | `c1_extract@v2` + `c2_extract@v1` | v4 | 10 |

All runs use `openai/gpt-4.1-mini`. The current `configs/models.yaml` points C1 at `c1_extract@v3`; no saved run used v3.

| Metric | Value | Run folder |
|---|---:|---|
| C0 field precision / recall (checker v1) | 0.7768 / 0.8044 | `20261108-212040-c0` |
| C0 field precision / recall (checker v2) | 0.9398 / 0.9227 | `20261108-212040-c0-rescored-v2` |
| C0 medication exact recall (v1 / v2) | 0.75 / 0.8125 | same two folders |
| C0 median / p95 latency | 6.05 s / 7.832 s | `20261108-212040-c0` |
| C0 cost per case | $0.001801 | `20261108-212040-c0` |
| C1 field precision / recall | 0.9577 / 0.9273 | `20261205-170852-c1` |
| C1 medication exact recall | 0.8125 | `20261205-170852-c1` |
| C1 median / p95 latency, cost per case | 20.589 s / 42.813 s, $0.003381 | `20261205-170852-c1` |
| C2 field precision / recall | 0.9346 / 0.9091 | `20261205-171211-c2` |
| C2 medication exact recall | 0.8125 | `20261205-171211-c2` |
| C2 median / p95 latency, cost per case | 19.256 s / 21.995 s, $0.002701 | `20261205-171211-c2` |

### Reconciliation (overnight W0)

An earlier version of this file showed C0 at 0.9395 / 0.9182 / 0.875 and 11.9 s median latency, and C1 and C2 values that also differ from the folders. **No saved folder contains those numbers**; they probably came from an earlier run that was overwritten. They were removed. Re-running `uv run python -m eval.rescore eval/results/20261108-212040-c0` reproduces the saved `-rescored-v2` summary exactly (checked during W0), so the folder values above are the reproducible ones.

The earlier text also said the C0 baseline was dated 2026-12-05; the C0 run folder is dated 2026-11-08 (the C1 and C2 runs are 2026-12-05).

### Why C1 and C2 report 0 semantic calls (not a bug)

The semantic verifier is called only for fields the rule-based validators mark **ambiguous**. In the saved C1 and C2 runs the validation reports contain 153 and 152 `supported`, 37 and 38 `missing`, 3 and 2 `unsupported`, and **0 `ambiguous`** findings. With nothing ambiguous, there is nothing to send to the verifier. The verifier is correctly wired (`pipeline/c1.py` calls it for ambiguous findings, and `tests/test_semantic_verifier.py` covers calls). It simply did not contribute on these 10 cases, so it cannot explain any score difference.

## Saved C0 baseline (checker v2)

`openai/gpt-4.1-mini`, prompt `c0_extract@v1`, 10 dev seed cases (still a draft pending clinical review). Source: `20261108-212040-c0-rescored-v2`.

| Metric | C0 |
|---|---:|
| Failed runs / retries | 0 / 0 |
| Field precision / recall | 0.9398 / 0.9227 |
| Negatives recall | 0.800 (13 extra negatives recorded) |
| Medication exact recall / precision | 0.8125 / 0.8125 |
| Missing-info recall | 0.9787 |
| Invented rate (raw and final) | 0.000 / 0.000 |
| Cost per case | $0.001801 |
| Latency median / p95 | 6.05 s / 7.832 s |

## C0, C1 and C2 comparison

A credentialed C2 dev benchmark was run on 2026-12-05. Docker images built, and a local Compose startup verified a healthy API, database and all four MCP services. The API health endpoint responded and a protected draft route rejected an unauthenticated request. Authenticated approval with a real OIDC issuer and doctor token remains unverified. Offline tests cover the C2 components with fakes.

| Metric | C0 (v2) | C1 | C2 |
|---|---:|---:|---:|
| Field precision / recall | 0.9398 / 0.9227 | 0.9577 / 0.9273 | 0.9346 / 0.9091 |
| Medication exact recall | 0.8125 | 0.8125 | 0.8125 |
| Invented rate raw / final | 0 / 0 | 0 / 0 | 0 / 0 |
| Model cost per case | $0.001801 | $0.003381 | $0.002701 |
| Median latency | 6.05 s | 20.589 s | 19.256 s |
| P95 latency | 7.832 s | 42.813 s | 21.995 s |

Source: `docs/evidence/20261205-171211-c2/comparison.json`.

**C2 does not meet the C0 no-regression gates:** field precision is 0.9346 vs 0.9398 and field recall is 0.9091 vs 0.9227. Medication exact recall equals C0 (0.8125), so "improved" is false. C1 passes the no-regression gates against C0 on precision and recall. Invented rates remain zero. Embedding cost for the whole 10-case C2 run was $0.00000234.

C2 must not be judged by added graph nodes or service calls: its context is review-only and cannot improve or change the C1-derived prescription values. The benchmark cases are synthetic development data and still need clinical review. Do not treat C2 as a quality pass.
