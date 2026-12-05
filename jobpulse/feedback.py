import json
import math
from typing import Iterable


def normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector] if norm else vector


def rocchio_update(
    query: Iterable[float],
    relevant: Iterable[Iterable[float]],
    not_relevant: Iterable[Iterable[float]],
    alpha: float = 1.0,
    beta: float = 0.75,
    gamma: float = 0.25,
) -> list[float]:
    query = list(query)
    relevant = [list(vector) for vector in relevant]
    not_relevant = [list(vector) for vector in not_relevant]
    dimension = len(query)
    relevant_mean = [sum(vector[i] for vector in relevant) / len(relevant) if relevant else 0.0 for i in range(dimension)]
    not_relevant_mean = [sum(vector[i] for vector in not_relevant) / len(not_relevant) if not_relevant else 0.0 for i in range(dimension)]
    updated = [
        alpha * query[i] + beta * relevant_mean[i] - gamma * not_relevant_mean[i]
        for i in range(dimension)
    ]
    return normalize(updated)
