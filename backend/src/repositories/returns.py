from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from src.constants import Action, Outcome, Source
from src.database import engine
from src.domain.returns import build_pool, choose, reconcile
from src.encoding import new_id, now_ms
from src.models import (
    allocation_numbers, allocations, range_conclusions, returned_ranges, usage_submissions,
)
from src.repositories.audit import record


class RangeOverlapError(Exception):
    """新登记的归还号段与已登记号段重叠。"""


class NumbersOutOfRangeError(Exception):
    """用号记录落在归还号段之外。"""


class PoolExhaustedError(Exception):
    """已放行余号不足以满足本次排号。"""


class PoolContendedError(Exception):
    """并发排号占用了同一批余号，需按最新结论重试。"""


def _latest_conclusion(connection, range_id: str):
    query = select(range_conclusions).where(range_conclusions.c.range_id == range_id)
    query = query.order_by(range_conclusions.c.version.desc()).limit(1)
    return connection.execute(query).mappings().first()


def create_return(handheld: str, first: int, last: int, actor: str):
    """登记归还号段。同一手持机同一闭区间重复登记时返回原记录，不重复入账。"""
    with engine.begin() as connection:
        natural = select(returned_ranges).where(
            returned_ranges.c.handheld == handheld,
            returned_ranges.c.first == first,
            returned_ranges.c.last == last,
        )
        existing = connection.execute(natural).mappings().first()
        if existing is not None:
            return dict(existing), False
        overlap = select(returned_ranges).where(
            returned_ranges.c.first <= last,
            returned_ranges.c.last >= first,
        )
        conflict = connection.execute(overlap).mappings().first()
        if conflict is not None:
            raise RangeOverlapError(
                f"overlaps returned range {conflict['handheld']} "
                f"[{conflict['first']}, {conflict['last']}]"
            )
        row = {
            "id": new_id(), "handheld": handheld, "first": first, "last": last,
            "owner": actor, "created_at_ms": now_ms(),
        }
        connection.execute(returned_ranges.insert().values(**row))
        record(connection, actor, Action.NEW_RETURN, row["id"])
        return row, True


def _reconcile_if_complete(connection, range_row, actor: str):
    """双方各自交齐才对账；结论有变化时写入新版本。"""
    rows = connection.execute(
        select(usage_submissions).where(usage_submissions.c.range_id == range_row["id"])
    ).mappings().all()
    ledger = sorted({n for row in rows if row["source"] == Source.LEDGER for n in row["numbers"]})
    register = sorted({n for row in rows if row["source"] == Source.REGISTER for n in row["numbers"]})
    if not any(row["source"] == Source.LEDGER for row in rows):
        return None
    if not any(row["source"] == Source.REGISTER for row in rows):
        return None
    latest = _latest_conclusion(connection, range_row["id"])
    if latest is not None and latest["ledger_used"] == ledger and latest["register_used"] == register:
        return dict(latest)
    verdict = reconcile(range_row["first"], range_row["last"], set(ledger), set(register))
    conclusion = {
        "id": new_id(), "range_id": range_row["id"],
        "version": (latest["version"] + 1) if latest is not None else 1,
        "outcome": verdict["outcome"], "ledger_used": ledger, "register_used": register,
        "released": verdict["released"], "created_at_ms": now_ms(),
    }
    connection.execute(range_conclusions.insert().values(**conclusion))
    record(connection, actor, Action.CONCLUSION, conclusion["id"])
    return conclusion


def submit_usage(range_id: str, source: str, batch_no: str, numbers: list[int], actor: str):
    """交付用号清册或旧库登记。原批重试返回原记录，不重复入账、不重复对账。"""
    with engine.begin() as connection:
        range_row = connection.execute(
            select(returned_ranges).where(returned_ranges.c.id == range_id)
        ).mappings().first()
        if range_row is None:
            return None
        outside = [n for n in numbers if not range_row["first"] <= n <= range_row["last"]]
        if outside:
            raise NumbersOutOfRangeError(
                f"numbers outside returned range [{range_row['first']}, {range_row['last']}]: "
                f"{outside[:5]}"
            )
        natural = select(usage_submissions).where(
            usage_submissions.c.range_id == range_id,
            usage_submissions.c.source == source,
            usage_submissions.c.batch_no == batch_no,
        )
        existing = connection.execute(natural).mappings().first()
        if existing is not None:
            return {"range": dict(range_row), "submission": dict(existing), "duplicate": True,
                    "conclusion": None}
        submission = {
            "id": new_id(), "range_id": range_id, "source": source, "batch_no": batch_no,
            "numbers": sorted(numbers), "actor": actor, "created_at_ms": now_ms(),
        }
        connection.execute(usage_submissions.insert().values(**submission))
        record(connection, actor, Action.SUBMISSION, submission["id"])
        conclusion = _reconcile_if_complete(connection, range_row, actor)
        return {"range": dict(range_row), "submission": submission, "duplicate": False,
                "conclusion": conclusion}


def _summary(row, conclusion) -> dict:
    item = {
        "id": row["id"], "handheld": row["handheld"], "first": row["first"],
        "last": row["last"], "owner": row["owner"], "created_at_ms": row["created_at_ms"],
        "outcome": Outcome.PENDING, "version": None, "released_count": 0,
    }
    if conclusion is not None:
        item["outcome"] = conclusion["outcome"]
        item["version"] = conclusion["version"]
        item["released_count"] = len(conclusion["released"])
    return item


def list_returns(limit: int, offset: int):
    query = select(returned_ranges).order_by(returned_ranges.c.created_at_ms.desc(),
                                             returned_ranges.c.id.desc())
    with engine.connect() as connection:
        rows = connection.execute(query.limit(limit).offset(offset)).mappings().all()
        return [_summary(row, _latest_conclusion(connection, row["id"])) for row in rows]


def get_return(range_id: str):
    with engine.connect() as connection:
        row = connection.execute(
            select(returned_ranges).where(returned_ranges.c.id == range_id)
        ).mappings().first()
        if row is None:
            return None
        submissions = connection.execute(
            select(usage_submissions).where(usage_submissions.c.range_id == range_id)
            .order_by(usage_submissions.c.created_at_ms, usage_submissions.c.id)
        ).mappings().all()
        conclusions = connection.execute(
            select(range_conclusions).where(range_conclusions.c.range_id == range_id)
            .order_by(range_conclusions.c.version)
        ).mappings().all()
        detail = _summary(row, conclusions[-1] if conclusions else None)
        detail["submissions"] = [dict(item) for item in submissions]
        detail["conclusions"] = [dict(item) for item in conclusions]
        return detail


def open_allocation(label: str, count: int, actor: str):
    """开排：按当前归还结论取余号，并把采用的结论快照存入依据。"""
    with engine.begin() as connection:
        ranges = connection.execute(
            select(returned_ranges).order_by(returned_ranges.c.first, returned_ranges.c.id)
        ).mappings().all()
        paired = [{"range": row, "conclusion": _latest_conclusion(connection, row["id"])}
                  for row in ranges]
        pool = build_pool(paired)
        taken = set(connection.execute(select(allocation_numbers.c.number)).scalars().all())
        assigned = choose(pool, taken, count)
        if assigned is None:
            raise PoolExhaustedError(
                f"only {len(pool) - len(taken & pool.keys())} released numbers available"
            )
        attribution = {}
        for number in assigned:
            attribution.setdefault(pool[number], 0)
            attribution[pool[number]] += 1
        basis = {
            "pool_size": len(pool) - len(taken & pool.keys()),
            "ranges": [{
                "range_id": item["range"]["id"],
                "handheld": item["range"]["handheld"],
                "first": item["range"]["first"],
                "last": item["range"]["last"],
                "conclusion_id": item["conclusion"]["id"] if item["conclusion"] else None,
                "version": item["conclusion"]["version"] if item["conclusion"] else None,
                "outcome": item["conclusion"]["outcome"] if item["conclusion"] else Outcome.PENDING,
                "released_count": len(item["conclusion"]["released"]) if item["conclusion"] else 0,
                "assigned_count": attribution.get(item["range"]["id"], 0),
            } for item in paired],
        }
        allocation = {
            "id": new_id(), "label": label, "actor": actor, "requested": count,
            "assigned": assigned, "basis": basis, "created_at_ms": now_ms(),
        }
        connection.execute(allocations.insert().values(**allocation))
        try:
            connection.execute(allocation_numbers.insert().values(
                [{"number": number, "allocation_id": allocation["id"]} for number in assigned]
            ))
        except IntegrityError as error:
            raise PoolContendedError("assigned numbers claimed by a concurrent allocation") from error
        record(connection, actor, Action.ALLOCATION, allocation["id"])
        return allocation


def list_allocations(limit: int, offset: int):
    assigned_count = (
        select(allocation_numbers.c.allocation_id, func.count().label("assigned_count"))
        .group_by(allocation_numbers.c.allocation_id).subquery()
    )
    columns = [column for column in allocations.c if column.name not in {"assigned", "basis"}]
    query = (
        select(*columns, func.coalesce(assigned_count.c.assigned_count, 0).label("assigned_count"))
        .outerjoin(assigned_count, assigned_count.c.allocation_id == allocations.c.id)
        .order_by(allocations.c.created_at_ms.desc(), allocations.c.id.desc())
    )
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(query.limit(limit).offset(offset)).mappings()]


def get_allocation(allocation_id: str):
    with engine.connect() as connection:
        row = connection.execute(
            select(allocations).where(allocations.c.id == allocation_id)
        ).mappings().first()
        return dict(row) if row else None
