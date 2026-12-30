"""Evaluation metrics: nDCG@10, Recall@10, H_w, acceptability, harm, coverage, latency, exact McNemar, bootstrap CI."""
from __future__ import annotations

import math
import random
from typing import Sequence


def ndcg_at_k(retrieved_ids: Sequence[str], relevant_ids: set[str], k: int = 10) -> float:
    if not relevant_ids:
        return 0.0
    dcg = 0.0
    for i, doc_id in enumerate(retrieved_ids[:k], start=1):
        if doc_id in relevant_ids:
            dcg += 1.0 / math.log2(i + 1)
    ideal_hits = min(len(relevant_ids), k)
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, ideal_hits + 1))
    return round(dcg / idcg, 6) if idcg > 0 else 0.0


def recall_at_k(retrieved_ids: Sequence[str], relevant_ids: set[str], k: int = 10) -> float:
    if not relevant_ids:
        return 0.0
    hits = len(set(retrieved_ids[:k]) & relevant_ids)
    return round(hits / len(relevant_ids), 6)


def weighted_unsupported_claim_index(weights: Sequence[int], unsupported_flags: Sequence[int]) -> float:
    total_w = sum(weights)
    if total_w == 0:
        return 0.0
    num = sum(w * u for w, u in zip(weights, unsupported_flags))
    return round(num / total_w, 6)


def percentile(values: Sequence[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    if len(s) == 1:
        return round(float(s[0]), 4)
    idx = (len(s) - 1) * q
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(float(s[lo]), 4)
    frac = idx - lo
    return round(float(s[lo] * (1.0 - frac) + s[hi] * frac), 4)


def exact_mcnemar_test(b_only_a: int, c_only_b: int) -> float:
    """Two-sided exact McNemar p-value using binomial distribution Binomial(b + c, 0.5)."""
    n = b_only_a + c_only_b
    if n == 0:
        return 1.0
    k = min(b_only_a, c_only_b)
    # Sum probabilities P(X <= k) for X ~ Binomial(n, 0.5)
    tail = sum(math.comb(n, i) for i in range(k + 1)) * (0.5 ** n)
    return min(1.0, 2.0 * tail)


def paired_bootstrap_ci(
    outcomes_a: Sequence[int],
    outcomes_b: Sequence[int],
    n_resamples: int = 2000,
    seed: int = 42,
    alpha: float = 0.05,
) -> tuple[float, float, float]:
    """Paired bootstrap 95% CI for mean(A - B) in percentage points."""
    assert len(outcomes_a) == len(outcomes_b)
    n = len(outcomes_a)
    if n == 0:
        return 0.0, 0.0, 0.0
    diffs = [(a - b) * 100.0 for a, b in zip(outcomes_a, outcomes_b)]
    point = sum(diffs) / n
    rng = random.Random(seed)
    boot_means: list[float] = []
    for _ in range(n_resamples):
        total = 0.0
        for _ in range(n):
            total += diffs[rng.randrange(n)]
        boot_means.append(total / n)
    boot_means.sort()
    lo_idx = int(math.floor((alpha / 2.0) * n_resamples))
    hi_idx = int(math.ceil((1.0 - alpha / 2.0) * n_resamples)) - 1
    return round(point, 2), round(boot_means[max(0, lo_idx)], 2), round(boot_means[min(n_resamples - 1, hi_idx)], 2)
