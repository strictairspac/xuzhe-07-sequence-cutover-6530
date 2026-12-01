"""归还号段对账与余号排号的纯函数部分。

规则：
- 用号清册与旧库登记各自交齐才对账；
- 两边用号对不上就保留整段，相符后只放行双方都没用过的号；
- 排号只从已放行的余号中取号，已被演练占用的号不再参与。
"""

from src.constants import Outcome


def reconcile(first: int, last: int, ledger_used: set[int], register_used: set[int]) -> dict:
    """对账：用号不一致保留整段；一致时放行区间内双方都没用过的号。"""
    if ledger_used != register_used:
        return {"outcome": Outcome.HELD, "released": []}
    used = ledger_used | register_used
    return {
        "outcome": Outcome.RELEASED,
        "released": [number for number in range(first, last + 1) if number not in used],
    }


def build_pool(ranges_with_conclusions) -> dict[int, str]:
    """把各号段最新归还结论中已放行的余号汇成排号池。

    每个余号记录其来源号段，便于值班员追溯排号依据。
    """
    pool: dict[int, str] = {}
    ordered = sorted(
        ranges_with_conclusions,
        key=lambda item: (item["range"]["first"], item["range"]["last"], item["range"]["id"]),
    )
    for item in ordered:
        conclusion = item["conclusion"]
        if conclusion is None or conclusion["outcome"] != Outcome.RELEASED:
            continue
        for number in conclusion["released"]:
            pool.setdefault(number, item["range"]["id"])
    return pool


def choose(pool: dict[int, str], taken: set[int], count: int) -> list[int] | None:
    """从排号池中按号码升序取 count 个未被占用的余号，不足则返回 None。"""
    available = sorted(number for number in pool if number not in taken)
    if len(available) < count:
        return None
    return available[:count]
