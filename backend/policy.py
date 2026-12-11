"""Policy engine. Every limit comes from data/seed/policies.json or the ledger, never from code.

Each check returns {"ok": bool, "rule": str, "reason": str, "approver_id": str | None}.
`reason` is a short sentence the agents read out as is.
"""

from __future__ import annotations


def fmt_pct(value: float) -> str:
    return f"{value:g}%"


def fmt_inr(amount: float) -> str:
    """Indian digit grouping: 250000 -> ₹2,50,000."""
    s = str(int(round(amount)))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups + [tail])
    return f"₹{s}"


def _result(violations: list[tuple[str, str]], approver_id: str | None) -> dict:
    if not violations:
        return {"ok": True, "rule": "", "reason": "", "approver_id": None}
    return {
        "ok": False,
        "rule": "+".join(rule for rule, _ in violations),
        "reason": " ".join(reason for _, reason in violations),
        "approver_id": approver_id,
    }


def check_order(order: dict, rep: dict, ledger: dict, retailer: dict, policies: dict) -> dict:
    """Check an order against the rep's discount limit and the retailer's credit limit.

    `order` needs `discount_pct` and `net_total` (INR, after discount).
    """
    violations: list[tuple[str, str]] = []

    limits = policies.get("discount_limit_pct", {})
    limit = limits.get(rep["person_id"], limits.get("default", 0))
    discount = order.get("discount_pct", 0) or 0
    if discount > limit:
        violations.append((
            "discount_limit",
            f"{fmt_pct(discount)} discount is above {rep['name']}'s {fmt_pct(limit)} limit.",
        ))

    available_credit = ledger["credit_limit"] - ledger["outstanding"]
    if order["net_total"] > available_credit:
        violations.append((
            "credit_limit",
            f"This {fmt_inr(order['net_total'])} order is above {retailer['name']}'s available credit "
            f"of {fmt_inr(max(available_credit, 0))}.",
        ))

    return _result(violations, rep.get("manager_id"))


# TODO(post-MVP, Workplace pack): check_expense(expense, employee, policies) using
# policies["expense_auto_approve_inr"], and check_leave(leave, employee, policies) using
# policies["leave_auto_approve_days"].
