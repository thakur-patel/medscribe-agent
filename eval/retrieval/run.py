"""Formulary retrieval eval: Recall@1/3/5, MRR and the confident-wrong-match rate.

Usage:
  uv run python -m eval.retrieval.run --variant baseline
  uv run python -m eval.retrieval.run --variant rrf
  uv run python -m eval.retrieval.run --variant rrf_norm
  uv run python -m eval.retrieval.run --variant rrf_norm_rerank

Variants (cumulative, one change at a time):
  baseline         weighted sum of lexical and vector scores (the current C2 setting)
  rrf              Reciprocal Rank Fusion replaces the weighted sum
  rrf_norm         rrf + code query normalisation (strength and form words, spacing, spelling)
  rrf_norm_rerank  rrf_norm + LLM rerank of the candidates (orders only)
Add --lexical-only to drop the vector side (no embedding calls).

"Confident": the top candidate is an exact match or has a lexical score of at least 0.85.
Confident-wrong: confident, and either the query has no gold entry or the gold is not first.
Candidates are review-only; this eval never changes a prescription.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

CONFIDENT_LEXICAL = 0.85
VARIANTS = ("baseline", "rrf", "rrf_norm", "rrf_norm_rerank")


def load_queries(path: str | Path = "eval/retrieval/queries.jsonl") -> list[dict[str, Any]]:
    rows = []
    for n, line in enumerate(Path(path).read_text().splitlines(), start=1):
        if line.strip() and not line.lstrip().startswith("#"):
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{n}: {exc}") from exc
    return rows


def is_confident(candidate: Any) -> bool:
    return bool(candidate.exact_match) or float(candidate.lexical_score) >= CONFIDENT_LEXICAL


def score(queries: list[dict[str, Any]], retriever: Any) -> dict[str, Any]:
    hits = {1: 0, 3: 0, 5: 0}
    rr = 0.0
    gold_n = 0
    none_n = 0
    confident_wrong = 0
    per_query = []
    for row in queries:
        ranked = retriever.retrieve(row["query"])
        ids = [c.source_id for c in ranked]
        top = ranked[0] if ranked else None
        gold = row["gold"]
        entry: dict[str, Any] = {"id": row["id"], "query": row["query"], "top": ids[:5]}
        if gold is None:
            none_n += 1
            wrong = top is not None and is_confident(top)
            confident_wrong += int(wrong)
            entry["confident_wrong"] = wrong
        else:
            gold_n += 1
            rank = ids.index(gold) + 1 if gold in ids else None
            for k in hits:
                hits[k] += int(rank is not None and rank <= k)
            rr += 1.0 / rank if rank else 0.0
            wrong = top is not None and is_confident(top) and ids[0] != gold
            confident_wrong += int(wrong)
            entry["rank"] = rank
            entry["confident_wrong"] = wrong
        per_query.append(entry)
    total = gold_n + none_n
    denom = max(gold_n, 1)
    return {
        "queries": total,
        "gold_queries": gold_n,
        "no_match_queries": none_n,
        "recall_at_1": round(hits[1] / denom, 4),
        "recall_at_3": round(hits[3] / denom, 4),
        "recall_at_5": round(hits[5] / denom, 4),
        "mrr": round(rr / denom, 4),
        "confident_wrong_rate": round(confident_wrong / total, 4),
        "confident_wrong_count": confident_wrong,
        "failures_at_1": [
            p["query"] for p in per_query if p.get("rank") not in (1,) and "rank" in p
        ],
        "per_query": per_query,
    }


def build_retriever(variant: str, lexical_only: bool):
    from dotenv import load_dotenv

    from medscribe.config import load_config
    from medscribe.mcp_servers.formulary import OpenRouterEmbeddingProvider
    from medscribe.retrieval.hybrid import HybridRetriever, load_formulary

    load_dotenv(".env")
    cfg = load_config()
    provider = None
    lexical_weight, vector_weight = (1.0, 0.0) if lexical_only else (0.5, 0.5)
    if not lexical_only:
        provider = OpenRouterEmbeddingProvider(
            model="openai/text-embedding-3-small",
            base_url=cfg.base_url,
            api_key=os.environ[cfg.api_key_env],
        )
    reranker = None
    if variant == "rrf_norm_rerank":
        from medscribe.llm import OpenRouterLLM
        from medscribe.retrieval.rerank import LLMReranker

        reranker = LLMReranker(
            OpenRouterLLM.from_config(cfg, "default"), cfg.prompt("c3_rerank").text
        )
    retriever = HybridRetriever(
        load_formulary(),
        embedding_provider=provider,
        lexical_weight=lexical_weight,
        vector_weight=vector_weight,
        top_k=5,
        fusion="weighted" if variant == "baseline" else "rrf",
        normalize_queries=variant in {"rrf_norm", "rrf_norm_rerank"},
        reranker=reranker,
    )
    return retriever, reranker


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--variant", choices=VARIANTS, required=True)
    parser.add_argument("--lexical-only", action="store_true")
    parser.add_argument("--queries", default="eval/retrieval/queries.jsonl")
    parser.add_argument("--results-dir", default="eval/results")
    args = parser.parse_args()

    retriever, reranker = build_retriever(args.variant, args.lexical_only)
    summary = score(load_queries(args.queries), retriever)
    summary["variant"] = args.variant
    summary["lexical_only"] = args.lexical_only
    summary["rerank_calls"] = getattr(reranker, "calls", 0)
    summary["cost_usd_total"] = round(getattr(reranker, "cost_usd", 0.0), 6)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    suffix = "-lex" if args.lexical_only else ""
    out = Path(args.results_dir) / f"{stamp}-retrieval-{args.variant}{suffix}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: v for k, v in summary.items() if k != "per_query"}, indent=2))
    print(f"Results written to {out.resolve()}")


if __name__ == "__main__":
    main()
