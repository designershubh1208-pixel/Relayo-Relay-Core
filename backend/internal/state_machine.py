from __future__ import annotations

from enum import Enum


class JobStatus(str, Enum):
    PENDING = "PENDING"
    WAITING_FOR_DEPS = "WAITING_FOR_DEPS"
    SCHEDULED = "SCHEDULED"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    RETRYING = "RETRYING"
    DEAD_LETTER = "DEAD_LETTER"
    CANCELLED = "CANCELLED"


ALLOWED_TRANSITIONS: dict[JobStatus, frozenset[JobStatus]] = {
    JobStatus.PENDING: frozenset({
        JobStatus.WAITING_FOR_DEPS,
        JobStatus.SCHEDULED,
        JobStatus.QUEUED,
        JobStatus.CANCELLED,
    }),
    JobStatus.WAITING_FOR_DEPS: frozenset({
        JobStatus.QUEUED,
        JobStatus.SCHEDULED,
        JobStatus.DEAD_LETTER,
        JobStatus.CANCELLED,
    }),
    JobStatus.SCHEDULED: frozenset({
        JobStatus.QUEUED,
        JobStatus.CANCELLED,
    }),
    JobStatus.QUEUED: frozenset({
        JobStatus.RUNNING,
        JobStatus.CANCELLED,
    }),
    JobStatus.RUNNING: frozenset({
        JobStatus.COMPLETED,
        JobStatus.RETRYING,
        JobStatus.DEAD_LETTER,
        JobStatus.QUEUED,  # Lease reaper re-queue on worker crash
    }),
    JobStatus.RETRYING: frozenset({
        JobStatus.SCHEDULED,
        JobStatus.QUEUED,
        JobStatus.DEAD_LETTER,
        JobStatus.CANCELLED,
    }),
    JobStatus.COMPLETED: frozenset(),
    JobStatus.CANCELLED: frozenset(),
    JobStatus.DEAD_LETTER: frozenset({
        JobStatus.QUEUED,  # Manual DLQ replay
    }),
}


class InvalidStateTransitionError(ValueError):
    """Raised when attempting an illegal job state transition."""

    def __init__(self, current: JobStatus | str, target: JobStatus | str) -> None:
        self.current = str(current)
        self.target = str(target)
        super().__init__(f"Invalid job state transition: {self.current} -> {self.target}")


def validate_transition(current: JobStatus | str, target: JobStatus | str) -> JobStatus:
    """Validate and return target JobStatus if transition is allowed; raise InvalidStateTransitionError otherwise."""
    curr_status = JobStatus(current)
    next_status = JobStatus(target)
    if next_status not in ALLOWED_TRANSITIONS[curr_status]:
        raise InvalidStateTransitionError(curr_status, next_status)
    return next_status
