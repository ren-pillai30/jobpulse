import math
from typing import Iterable


def precision(labels: Iterable[int]) -> float:
    values = list(labels)
    return sum(values) / len(values) if values else 0.0


def weighted_recall(labels: Iterable[int], weights: Iterable[float]) -> float:
    labels, weights = list(labels), list(weights)
    return sum(label * weight for label, weight in zip(labels, weights)) / sum(weights) if weights else 0.0


def precision_at_k(labels: Iterable[int], k: int) -> float:
    values = list(labels)[:k]
    return sum(values) / k if k else 0.0


def ndcg_at_k(labels: Iterable[int], k: int) -> float:
    values = list(labels)[:k]
    dcg = sum((2 ** value - 1) / math.log2(index + 2) for index, value in enumerate(values))
    ideal = sorted(values, reverse=True)
    idcg = sum((2 ** value - 1) / math.log2(index + 2) for index, value in enumerate(ideal))
    return dcg / idcg if idcg else 0.0
