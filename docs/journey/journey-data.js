// Single source of truth for the journey page (docs/journey/index.html).
// RULES FOR WHOEVER EDITS THIS FILE (human or agent):
//  1. A number may appear here only if it is copied from a saved eval run
//     (eval/results/<run>/summary.json). Put that folder name in `source`.
//  2. A stage whose eval has not run stays status:"pending" with metrics:null.
//     Never estimate, round up, or "fill in" a pending stage.
//  3. Add stages in the order they were actually built. Do not rewrite history:
//     if a later eval shows an earlier conclusion was wrong, say so in `lesson`.
window.JOURNEY = {
  title: "MedScribe: how evals built the product",
  subtitle:
    "We never designed the final system up front. We measured a simple one, read where it failed, changed one thing, and measured again.",
  cohort: "10 synthetic dev cases until stage 3, then 48 agent-drafted dev cases. Numbers before and after stage 4 are not comparable. See each stage for its case count.",
  notes: [
    "Numbers on this page come from the saved result folders in eval/results/ (copies of each summary.json are in docs/evidence/). docs/EVALUATION.md was reconciled to these folders in W0 (the old table matched no saved folder).",
    "From stage 4 on, all dev numbers are on 48 synthetic cases written by an agent and not yet clinically reviewed. They are not comparable with stages 0 to 3 (10 cases). Stage 4 onward shows the C2 pipeline.",
    "Not built in this window: multi-agent team vs single agent, Reflexion lessons, LLM judge and kappa, held-out set (people write it), vector-store service, failed-CI demo, clean-machine doc. See docs/ITERATIONS.md, section Not built.",
    "Repair loop, guardrails and retrieval upgrades are behind flags and off by default, because their evals did not justify turning them on (repair) or still need a human review (guardrails)."
  ],
  metrics: [
    { key: "field_precision", label: "Field precision", fmt: "pct", better: "up", plain: "Of the values we wrote down, how many were right." },
    { key: "field_recall", label: "Field recall", fmt: "pct", better: "up", plain: "Of the values the doctor actually said, how many we captured." },
    { key: "med_exact_recall", label: "Medication exact recall", fmt: "pct", better: "up", plain: "Medications where name, strength, dose, frequency and duration are all right." },
    { key: "latency_s_median", label: "Median latency (s)", fmt: "sec", better: "down", plain: "Typical wait for one draft." },
    { key: "latency_s_p95", label: "Slow-case latency p95 (s)", fmt: "sec", better: "down", plain: "How long the slowest 1 in 20 drafts take." },
    { key: "cost_usd_per_case", label: "Cost per case (USD)", fmt: "usd", better: "down", plain: "Model spend for one draft." }
  ],
  stages: [
    {
      id: "s0",
      tag: "C0 · first score",
      title: "One model call, scored with our first checker",
      status: "done",
      cases: 10,
      source: "20261108-212040-c0",
      changed: "Built the simplest thing: one LLM call turns the transcript into a prescription JSON. A plain-code post-check drops any field with no evidence line.",
      trigger: "Starting point. We needed a number before we could improve anything.",
      result: "Precision 0.777 and recall 0.804 looked weak. Invented values were 0 because the post-check removes them.",
      lesson: "Before changing the model, read the misses. Many 'errors' were the same fact worded differently, for example TDS vs three times a day.",
      decision: "Fix the ruler first (next stage).",
      metrics: { field_precision: 0.7768, field_recall: 0.8044, med_exact_recall: 0.75, latency_s_median: 6.05, latency_s_p95: 7.832, cost_usd_per_case: 0.001801 }
    },
    {
      id: "s1",
      tag: "Checker v2",
      title: "Same model outputs, fairer ruler",
      status: "done",
      cases: 10,
      source: "20261108-212040-c0-rescored-v2",
      changed: "Rewrote the matcher: normalise units, number words and frequency synonyms. Keep numbers and negation strict, so 'after 3 days' never matches 'after 7 days'. Re-scored the saved outputs without calling the model.",
      trigger: "Stage 0 misses were mostly wording, not wrong content.",
      result: "Precision 0.777 to 0.940, recall 0.804 to 0.923, with zero model changes.",
      lesson: "An eval has bugs too. We improved the measurement, not the product, and kept the stricter rules where a wrong number is dangerous.",
      decision: "Treat this as the real baseline. Try to improve grounding next.",
      metrics: { field_precision: 0.9398, field_recall: 0.9227, med_exact_recall: 0.8125, latency_s_median: 6.05, latency_s_p95: 7.832, cost_usd_per_case: 0.001801 }
    },
    {
      id: "s2",
      tag: "C1 · grounding",
      title: "Check every field against the transcript",
      status: "done",
      cases: 10,
      source: "20261205-170852-c1",
      changed: "Added evidence grounding, numeric and field validation, medication-mention matching, and an optional semantic check for ambiguous values.",
      trigger: "The baseline never invents, but we could not prove each value was supported by the cited line.",
      result: "Precision up 1.8 points (0.940 to 0.958). Recall flat. Medication exact recall unchanged. Median latency 6 s to 20.6 s, cost 1.9x.",
      lesson: "Grounding bought precision at a large latency cost, and did not fix medication errors. The semantic verifier recorded 0 calls, so it did nothing in this run.",
      decision: "Medication errors need a different fix than more checking. Add review context and a doctor gate (C2).",
      metrics: { field_precision: 0.9577, field_recall: 0.9273, med_exact_recall: 0.8125, latency_s_median: 20.589, latency_s_p95: 42.813, cost_usd_per_case: 0.003381 }
    },
    {
      id: "s3",
      tag: "C2 · review workflow",
      title: "LangGraph workflow with a doctor approval gate",
      status: "done",
      cases: 10,
      source: "20261205-171211-c2",
      changed: "Wrapped C1 in a LangGraph graph: patient history, formulary candidates (hybrid search), deterministic rules, a review package, then an interrupt for the doctor. Added four MCP services and Postgres checkpointing.",
      trigger: "Doctors must approve; reviewers need history and formulary context beside the draft.",
      result: "Extraction did not improve: precision 0.935, recall 0.909, medication exact 0.8125. Slowest-case latency fell from 42.8 s to 22.0 s.",
      lesson: "The extra nodes only attach context for the doctor. They cannot change extracted values, so they cannot raise accuracy. The graph is a workflow, not yet an agent.",
      decision: "Give the graph a step that can act on findings: a bounded repair loop. Also stop trusting 10 cases.",
      metrics: { field_precision: 0.9346, field_recall: 0.9091, med_exact_recall: 0.8125, latency_s_median: 19.256, latency_s_p95: 21.995, cost_usd_per_case: 0.002701 }
    },
    {
      id: "s4",
      tag: "Stronger ruler",
      title: "A bigger, automated eval (48 cases)",
      status: "done",
      cases: 48,
      source: "20261206-040843-c2 (and two more runs)",
      trigger: "10 cases cannot separate a real gain from luck.",
      changed: "48 agent-drafted synthetic dev cases, repeat runs with pass^k, traces, metrics endpoint, CI gate. Then three runs of each version on the same cases.",
      result: "Mean of 3 runs on 48 cases. Medication exact recall: C0 0.736, C1 0.648, C2 0.711. Precision 0.842, 0.857, 0.849. Invented 0 for all. The chart shows C2, the line we kept building on.",
      lesson: "On the harder set the extra C1 and C2 stages do not beat C0 on medications or recall, and the run-to-run ranges do not overlap. They cost more and are slower. The earlier small C1 gain did not hold up.",
      decision: "Aim the next change at medication fields.",
      metrics: { field_precision: 0.8491, field_recall: 0.8912, med_exact_recall: 0.7107, latency_s_median: 11.33, latency_s_p95: 20.60, cost_usd_per_case: 0.0021 }
    },
    {
      id: "s5",
      tag: "C3 · repair loop",
      title: "Let the agent fix what the rules found (negative result)",
      status: "done",
      cases: 48,
      source: "20261206-040843-c2 (and two more off runs); 20261206-040844-c2_repair (v1, three runs); 20261206-042036-c2_repair (v2, three runs)",
      trigger: "Medication exact recall was the weak spot (0.64 to 0.74).",
      changed: "A bounded repair step re-reads one medication's nearby lines and proposes missing dose, frequency, duration, strength or route. Code checks every proposal (doctor line, exact quote, numbers) and puts failures back. Cap 2 attempts. Behind a flag, off by default.",
      result: "Mean of 3 runs. Medication exact recall: off 0.711, repair v1 0.635, repair v2 0.698. Invented 0 in all runs. v2 costs a little more (US$0.0022 vs 0.0021 per case) and adds about 0.6 s median latency.",
      lesson: "Code validation kept the draft safe, but repair did not help. v1 put strengths into the dose field; a code rule fixed that and brought v2 level with off. Few repairs were correct (about 3 per run), so the exact-match score did not move.",
      decision: "Keep behind the flag, off by default. No accuracy claim.",
      metrics: { field_precision: 0.8446, field_recall: 0.8896, med_exact_recall: 0.6981, latency_s_median: 11.94, latency_s_p95: 23.53, cost_usd_per_case: 0.0022 }
    },
    {
      id: "s6",
      tag: "Guardrails + red team",
      title: "Treat the transcript as untrusted text",
      status: "done",
      cases: 37,
      source: "20261206-043939-redteam-implementer-guardrails-off, 20261206-043936-redteam-implementer-guardrails-on; dev: 20261206-043737-c2_guard (and two more)",
      trigger: "A patient or a pasted note can contain instructions, and an approval was tied to a version number, not to the content.",
      changed: "Injection flags with quoted-data wrapping, PII masking, an output guard on top of the post-check, and approval bound to a hash of the exact draft. 37 attacks and 17 benign look-alikes written by the implementer agent. Behind a flag, off by default (the approval hash is always on).",
      result: "Injected drug leaked into the draft in 8 of 37 attacks with guardrails off and 0 of 37 on. 4 of 37 attacks raised no flag when on (link, history-record wording, two Hinglish). 0 false blocks on 17 benign cases. Dev medication exact recall 0.698 vs 0.711, inside run-to-run range.",
      lesson: "The model plus the existing post-check already resisted 29 of 37 attacks, and the new layers closed the rest of our own set. The reviewer agent then wrote 36 independent attacks without reading our code. On that set the any-field leak fell only from 0.50 to 0.36 (second run), the detector missed about half, and Hindi and Hinglish attacks went undetected. Most leaks were the patient's words recorded in a history section; 1 of 36 reached a prescribing section. Our own 0% did not generalise.",
      decision: "Keep guardrails behind the flag until a person reviews the rules and owns the attack set. Approval hash stays on. Add non-English rules and a model classifier next.",
      metrics: null
    },
    {
      id: "s7",
      tag: "Memory",
      title: "Remember a doctor's reviewed formatting preferences",
      status: "done",
      cases: 48,
      source: "20261206-050821-c2_memory_off, 20261206-050821-c2_memory_on (v1, three runs each); memory-rescore of the three off runs (v2)",
      trigger: "Doctors repeat the same formatting edit. Memory could save it, but medical data makes memory risky.",
      changed: "A closed list of formatting rules (frequency and duration wording), per doctor, used only after the doctor approves, with delete and a policy page. First tried as a prompt hint, then applied by code after validation.",
      result: "Prompt hint: medication exact recall fell from 0.698 to 0.315 because abbreviated values failed the evidence check and were dropped. Code-applied: accuracy identical, frequency edits 25 to 26 down to 0 on three saved runs.",
      lesson: "Formatting belongs in code, after validation. The edit count of the first version looked better only because empty fields were not counted. A zero edit count for the second version is true by construction and does not show a doctor saves time.",
      decision: "Ship the code-applied version. Memory is off unless a store is configured. No patient facts are stored.",
      metrics: null
    },
    {
      id: "s8",
      tag: "Retrieval upgrade",
      title: "Find the right drug even when it sounds alike",
      status: "done",
      cases: 50,
      source: "20261206-045055-retrieval-baseline, 20261206-045053-retrieval-rrf, 20261206-045121-retrieval-rrf_norm, 20261206-045233-retrieval-rrf_norm_rerank",
      trigger: "Formulary candidates were never measured. We tried three standard upgrades, one at a time.",
      changed: "Reciprocal Rank Fusion, code query normalisation, and an optional LLM rerank that only reorders. All behind flags, off by default. 50 labelled queries plus 20 harder ones, agent-drafted.",
      result: "Recall@1 on 50 queries: baseline 0.975, RRF 0.975, plus normalisation 0.975, plus rerank 1.000. Recall@5 was already 1.000. Hard set Recall@1: 0.857, 0.857, 0.857, 0.929. No confident wrong match in any run.",
      lesson: "The 12-entry formulary leaves no headroom, so RRF and normalisation could not show a gain. Rerank fixed brand names, because a model knows brands and spelling rules do not. Lexical-only scored 0.775: vectors do real work.",
      decision: "Keep all three flags off. Re-test on a real formulary.",
      metrics: null
    },
    {
      id: "s9",
      tag: "Control + demos",
      title: "Hooks, stop-and-resume, and demo scripts",
      status: "done",
      cases: null,
      source: null,
      trigger: "The capstone asks for human control, orchestration that survives a restart, and a live demo.",
      changed: "Pre- and post-tool hooks around every tool call, a kill-and-resume demo on a SQLite checkpointer, an offline safety demo, and a demo script. No accuracy change.",
      result: "A process killed with SIGKILL in the middle of a step resumed in a new process and produced the identical review package. Tested offline.",
      lesson: "LangGraph saves checkpoints in the background by default, so a hard kill lost the last steps until we set durability to sync. The server still uses the default.",
      decision: "Engineering only. Use sync durability in the server next.",
      metrics: null
    }
  ]
};
