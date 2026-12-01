from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"


class Status(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Action(StrEnum):
    NEW_INPUT = "input.created"
    QUEUE = "run.queued"
    COMPLETE = "run.finished"
    NEW_RETURN = "return.registered"
    SUBMISSION = "return.usage_submitted"
    CONCLUSION = "return.concluded"
    ALLOCATION = "allocation.opened"


class Source(StrEnum):
    LEDGER = "ledger"
    REGISTER = "register"


class Outcome(StrEnum):
    PENDING = "pending"
    HELD = "held"
    RELEASED = "released"


WRITERS = frozenset({Role.ADMIN, Role.OPERATOR})
LEASE_MS = 60_000
MAX_ATTEMPTS = 3
