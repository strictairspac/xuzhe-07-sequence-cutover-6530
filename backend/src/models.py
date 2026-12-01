from sqlalchemy import (
    JSON, BigInteger, Boolean, Column, ForeignKey, Index, Integer, MetaData, String, Table, Text,
)


metadata = MetaData()
users = Table(
    "users", metadata,
    Column("email", String(160), primary_key=True),
    Column("role", String(16), nullable=False),
    Column("password_hash", String(256), nullable=False),
)
inputs = Table(
    "input_batches", metadata,
    Column("id", String(36), primary_key=True),
    Column("label", String(100), nullable=False),
    Column("owner", String(160), ForeignKey("users.email"), nullable=False),
    Column("checksum", String(64), nullable=False),
    Column("payload", JSON, nullable=False),
    Column("is_demo", Boolean, nullable=False),
    Column("created_at_ms", BigInteger, nullable=False),
)
runs = Table(
    "runs", metadata,
    Column("id", String(36), primary_key=True),
    Column("input_id", String(36), ForeignKey("input_batches.id"), nullable=False),
    Column("actor", String(160), ForeignKey("users.email"), nullable=False),
    Column("status", String(16), nullable=False),
    Column("created_at_ms", BigInteger, nullable=False),
    Column("finished_at_ms", BigInteger),
    Column("attempts", Integer, nullable=False),
    Column("claim", String(36)),
    Column("lease_at_ms", BigInteger),
    Column("error", Text),
    Index("runs_claim_order", "status", "created_at_ms"),
)
results = Table(
    "run_evidence", metadata,
    Column("run_id", String(36), ForeignKey("runs.id"), primary_key=True),
    Column("checksum", String(64), nullable=False),
    Column("evidence", JSON, nullable=False),
)
audits = Table(
    "audit_events", metadata,
    Column("id", String(36), primary_key=True),
    Column("actor", String(160), ForeignKey("users.email"), nullable=False),
    Column("action", String(24), nullable=False),
    Column("subject", String(36), nullable=False),
    Column("created_at_ms", BigInteger, nullable=False),
    Index("audit_created", "created_at_ms"),
)
returned_ranges = Table(
    "returned_ranges", metadata,
    Column("id", String(36), primary_key=True),
    Column("handheld", String(24), nullable=False),
    Column("first", BigInteger, nullable=False),
    Column("last", BigInteger, nullable=False),
    Column("owner", String(160), ForeignKey("users.email"), nullable=False),
    Column("created_at_ms", BigInteger, nullable=False),
    # 同一台手持机的同一段归还只登记一次，重试不重复入账。
    Index("returned_ranges_natural", "handheld", "first", "last", unique=True),
)
usage_submissions = Table(
    "usage_submissions", metadata,
    Column("id", String(36), primary_key=True),
    Column("range_id", String(36), ForeignKey("returned_ranges.id"), nullable=False),
    Column("source", String(16), nullable=False),
    Column("batch_no", String(64), nullable=False),
    Column("numbers", JSON, nullable=False),
    Column("actor", String(160), ForeignKey("users.email"), nullable=False),
    Column("created_at_ms", BigInteger, nullable=False),
    # 原批重试不重复入账：号段、来源、批号三者唯一。
    Index("usage_submissions_natural", "range_id", "source", "batch_no", unique=True),
)
range_conclusions = Table(
    "range_conclusions", metadata,
    Column("id", String(36), primary_key=True),
    Column("range_id", String(36), ForeignKey("returned_ranges.id"), nullable=False),
    Column("version", Integer, nullable=False),
    Column("outcome", String(16), nullable=False),
    Column("ledger_used", JSON, nullable=False),
    Column("register_used", JSON, nullable=False),
    Column("released", JSON, nullable=False),
    Column("created_at_ms", BigInteger, nullable=False),
    Index("range_conclusions_version", "range_id", "version", unique=True),
)
allocations = Table(
    "allocations", metadata,
    Column("id", String(36), primary_key=True),
    Column("label", String(100), nullable=False),
    Column("actor", String(160), ForeignKey("users.email"), nullable=False),
    Column("requested", Integer, nullable=False),
    Column("assigned", JSON, nullable=False),
    # 开排时采用的归还结论快照，已开始的演练按原依据跑完。
    Column("basis", JSON, nullable=False),
    Column("created_at_ms", BigInteger, nullable=False),
)
allocation_numbers = Table(
    "allocation_numbers", metadata,
    Column("number", BigInteger, primary_key=True),
    Column("allocation_id", String(36), ForeignKey("allocations.id"), nullable=False),
)
