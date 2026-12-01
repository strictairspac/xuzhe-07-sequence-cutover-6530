import json
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import func, select

from src.config import DEMO_PASSWORD, PROJECT
from src.constants import Role, Source
from src.database import engine
from src.domain.fixtures import SAMPLE
from src.domain.inputs import Payload
from src.encoding import checksum, now_ms
from src.models import allocations, inputs, users
from src.repositories.returns import PoolExhaustedError, create_return, open_allocation, submit_usage
from src.repositories.seed import insert_if_missing
from src.security.passwords import hash_password

# 归还对账演示：一段相符放行余号、一段对不上保留整段、一段登记未交齐。
RETURN_PLAN = [
    ("YL-FOREST-02", 81238, 81244, [81238, 81240], [81238, 81240]),
    ("YL-RIDGE-07", 81260, 81266, [81261], [81261, 81262]),
    ("YL-VALLEY-03", 81270, 81275, [81272], None),
]
SAMPLE_ALLOCATION = ("演练样本", 3)


def seed_returns(actor: str = "admin@demo.local") -> dict:
    ranges = 0
    for handheld, first, last, ledger, register in RETURN_PLAN:
        row, created = create_return(handheld, first, last, actor)
        ranges += created
        if ledger is not None:
            submit_usage(row["id"], Source.LEDGER, f"{handheld}-L1", ledger, actor)
        if register is not None:
            submit_usage(row["id"], Source.REGISTER, f"{handheld}-R1", register, actor)
    label, count = SAMPLE_ALLOCATION
    with engine.connect() as connection:
        existing = connection.execute(select(allocations.c.id).where(allocations.c.label == label))
        seeded_allocation = existing.first() is not None
    if not seeded_allocation:
        try:
            open_allocation(label, count, actor)
        except PoolExhaustedError:
            pass
    return {"return_ranges_seeded": ranges}


def seed() -> dict:
    parsed = Payload.model_validate(SAMPLE).model_dump(mode="json")
    with engine.begin() as connection:
        for role in Role:
            email = f"{role}@demo.local"
            if connection.execute(select(users.c.email).where(users.c.email == email)).first() is None:
                insert_if_missing(connection, users, {
                    "email": email, "role": role, "password_hash": hash_password(DEMO_PASSWORD),
                }, "email")
        demo_id = str(uuid5(NAMESPACE_URL, f"{PROJECT}/demo"))
        insert_if_missing(connection, inputs, {
            "id": demo_id, "label": "交班样本", "owner": "admin@demo.local",
            "checksum": checksum(parsed), "payload": parsed, "is_demo": True, "created_at_ms": now_ms(),
        }, "id")
        summary = {
            "users": connection.scalar(select(func.count()).select_from(users)),
            "batches": connection.scalar(select(func.count()).select_from(inputs)),
            "sample_id": demo_id,
        }
    summary.update(seed_returns())
    return summary


if __name__ == "__main__":
    print(json.dumps(seed(), ensure_ascii=False))
