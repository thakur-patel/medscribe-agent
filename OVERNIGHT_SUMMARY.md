# Overnight summary (6 December 2026)

**PRs (implementer):** #12 W1 stronger ruler, #13 W2 repair loop, #14 W3 guardrails and hash-bound approval, #16 W5 retrieval, #17 W3b red-team split, #18 W9 hooks and resume demo, #19 W4 style memory, #20 W10 wrap-up (label `impl-complete`). W0 was #10. Reviewer: #11, #15.

**Spend:** about US$3.9 on real-model runs in total (the log's running total is US$3.945, including the reviewer's US$0.31). Cap was US$6.

**What worked**
- 48-case dev set, three runs per version: C0 is best on medication exact recall (0.736), C1 0.648, C2 0.711. Ranges do not overlap.
- Approval bound to a SHA-256 of the draft, tested for stale hash, edit after approve, and missing hash.
- Stop-and-resume demo (kill with SIGKILL, resume in a new process, identical package).
- Tool hooks, offline safety demo, architecture page, journey page, talk track.

**What did not work (reported honestly)**
- Repair loop: no gain (0.711 off vs 0.698 on); the first version made it worse.
- Guardrails: 0% leaks on our own attacks, but the reviewer's independent set leaked 36% (any field). Not tuned afterwards.
- Retrieval: RRF and query normalisation changed nothing on a 12-drug formulary; rerank fixed brand names.
- Memory v1 (rule in the prompt) dropped values (medication exact 0.698 to 0.315); replaced by code-applied style.

**Not built:** multi-agent team and single agent, Reflexion, judge and kappa, held-out set (people write it), vector-store service, failed-CI demo, clean-machine doc, plan object and tool-choice step in the repair loop.

**Top risks**
1. Dev cases are agent-drafted and not clinically reviewed.
2. No held-out result exists.
3. Independent red team shows weak guardrails (Hindi and Hinglish undetected).
4. Real OIDC never tested; approve API now needs `expected_hash` (web client updated, `tsc` not run); `doctor_approvals` has a new column that needs a migration.
5. Compose stack with Prometheus and Grafana was checked with `docker compose config` only.

**Needs a human:** see `docs/ASSUMPTIONS.md`, section "Needs a human".
