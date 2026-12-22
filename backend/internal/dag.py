from __future__ import annotations

from collections import deque
from uuid import UUID


class CycleDetectedError(ValueError):
    """Raised when adding DAG dependencies would create a cycle."""

    def __init__(self, message: str = "Dependency graph contains a cycle") -> None:
        super().__init__(message)


def detect_cycle_in_graph(
    edges: dict[UUID, list[UUID]],
    new_node: UUID,
    depends_on: list[UUID],
) -> bool:
    """
    Determine whether adding directed edges `parent -> new_node` for each `parent in depends_on`
    creates a cycle in the DAG.

    `edges` maps parent_job_id -> list[child_job_id].
    A cycle exists if `new_node` is in `depends_on`, or if `new_node` can reach any `parent in depends_on`
    following existing parent -> child edges.
    """
    if not depends_on:
        return False

    dep_set = set(depends_on)
    if new_node in dep_set:
        return True

    visited: set[UUID] = set()
    queue: deque[UUID] = deque([new_node])
    while queue:
        current = queue.popleft()
        if current in dep_set:
            return True
        if current in visited:
            continue
        visited.add(current)
        for child in edges.get(current, ()):
            if child not in visited:
                queue.append(child)
    return False


def topological_sort(nodes: list[UUID], edges: dict[UUID, list[UUID]]) -> list[UUID]:
    """Kahn's algorithm topological sort; raises CycleDetectedError if graph has a cycle."""
    in_degree: dict[UUID, int] = {n: 0 for n in nodes}
    for parent, children in edges.items():
        if parent not in in_degree:
            in_degree[parent] = 0
        for child in children:
            in_degree[child] = in_degree.get(child, 0) + 1

    queue: deque[UUID] = deque([n for n, deg in in_degree.items() if deg == 0])
    order: list[UUID] = []

    while queue:
        curr = queue.popleft()
        order.append(curr)
        for child in edges.get(curr, ()):
            in_degree[child] -= 1
            if in_degree[child] == 0:
                queue.append(child)

    if len(order) != len(in_degree):
        raise CycleDetectedError("Cycle detected during topological sort")
    return order
