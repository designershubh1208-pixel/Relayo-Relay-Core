from __future__ import annotations

import random
import sys
from pathlib import Path
from uuid import uuid4

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.internal.auth_utils import DEFAULT_SESSION_TTL_SEC, create_session_token, verify_session_token
from backend.internal.backoff import calculate_backoff_seconds
from backend.internal.dag import CycleDetectedError, detect_cycle_in_graph, topological_sort
from backend.internal.state_machine import (
    InvalidStateTransitionError,
    JobStatus,
    validate_transition,
)


def test_state_machine_valid_transitions() -> None:
    assert validate_transition(JobStatus.PENDING, JobStatus.WAITING_FOR_DEPS) == JobStatus.WAITING_FOR_DEPS
    assert validate_transition(JobStatus.PENDING, JobStatus.SCHEDULED) == JobStatus.SCHEDULED
    assert validate_transition(JobStatus.PENDING, JobStatus.QUEUED) == JobStatus.QUEUED
    assert validate_transition(JobStatus.WAITING_FOR_DEPS, JobStatus.QUEUED) == JobStatus.QUEUED
    assert validate_transition(JobStatus.SCHEDULED, JobStatus.QUEUED) == JobStatus.QUEUED
    assert validate_transition(JobStatus.QUEUED, JobStatus.RUNNING) == JobStatus.RUNNING
    assert validate_transition(JobStatus.RUNNING, JobStatus.COMPLETED) == JobStatus.COMPLETED
    assert validate_transition(JobStatus.RUNNING, JobStatus.RETRYING) == JobStatus.RETRYING
    assert validate_transition(JobStatus.RUNNING, JobStatus.DEAD_LETTER) == JobStatus.DEAD_LETTER
    assert validate_transition(JobStatus.RUNNING, JobStatus.QUEUED) == JobStatus.QUEUED
    assert validate_transition(JobStatus.RETRYING, JobStatus.QUEUED) == JobStatus.QUEUED
    assert validate_transition(JobStatus.DEAD_LETTER, JobStatus.QUEUED) == JobStatus.QUEUED


def test_state_machine_invalid_transitions() -> None:
    invalid_pairs = [
        (JobStatus.COMPLETED, JobStatus.QUEUED),
        (JobStatus.COMPLETED, JobStatus.RUNNING),
        (JobStatus.QUEUED, JobStatus.COMPLETED),
        (JobStatus.PENDING, JobStatus.RUNNING),
        (JobStatus.WAITING_FOR_DEPS, JobStatus.RUNNING),
        (JobStatus.DEAD_LETTER, JobStatus.COMPLETED),
    ]
    for curr, target in invalid_pairs:
        with pytest.raises(InvalidStateTransitionError):
            validate_transition(curr, target)


def test_exponential_backoff_bounds_and_jitter() -> None:
    rng = random.Random(42)
    for attempt in range(0, 8):
        cap = min(60.0, 1.0 * (2 ** attempt))
        samples = [
            calculate_backoff_seconds(attempt=attempt, base_sec=1.0, max_sec=60.0, rng=rng)
            for _ in range(50)
        ]
        assert all(0.0 <= s <= cap for s in samples)
        assert len(set(samples)) > 10  # Jitter spreads values

    with pytest.raises(ValueError):
        calculate_backoff_seconds(attempt=-1)


def test_dag_cycle_detection_and_topological_sort() -> None:
    a, b, c, d = uuid4(), uuid4(), uuid4(), uuid4()
    # Diamond: A -> B, A -> C, B -> D, C -> D
    edges = {a: [b, c], b: [d], c: [d]}
    assert detect_cycle_in_graph(edges, d, [b, c]) is False
    assert detect_cycle_in_graph(edges, a, [a]) is True  # Self-loop
    assert detect_cycle_in_graph(edges, a, [d]) is True  # d reachable from a -> adding d -> a creates cycle!

    order = topological_sort([a, b, c, d], edges)
    assert order.index(a) < order.index(b)
    assert order.index(a) < order.index(c)
    assert order.index(b) < order.index(d)
    assert order.index(c) < order.index(d)

    cyclic_edges = {a: [b], b: [c], c: [a]}
    with pytest.raises(CycleDetectedError):
        topological_sort([a, b, c], cyclic_edges)


def test_session_token_20_day_ttl_and_expiry() -> None:
    assert DEFAULT_SESSION_TTL_SEC == 20 * 86400
    pepper = "test-pepper-secret"
    uid = str(uuid4())

    valid_tok = create_session_token(uid, pepper)
    assert verify_session_token(valid_tok, pepper) == uid
    assert verify_session_token(valid_tok, "wrong-pepper") is None

    expired_tok = create_session_token(uid, pepper, ttl_sec=-10)
    assert verify_session_token(expired_tok, pepper) is None
