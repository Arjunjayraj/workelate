
"""Renewal challenge starter."""
import argparse
import json
import re
from pathlib import Path
from datetime import datetime, timedelta

TABLES = [
    "access", "chat", "documents", "handoffs", "mail",
    "policy", "reminders", "signoffs", "staff", "tasks"
]

GROUPS = ["agreement", "price", "approval", "followup", "next"]


def read(folder, name):
    with (folder / (name + ".jsonl")).open(encoding="utf-8") as records:
        for line in records:
            if line.strip():
                yield json.loads(line)


def parse_time(value):
    if not value:
        return None
    return datetime.fromisoformat(value)


def visible_by(record, question_time):
    recorded = parse_time(record.get("at"))
    effective = parse_time(record.get("effective"))

    return (
        recorded is not None
        and effective is not None
        and recorded <= question_time
        and effective <= question_time
    )


def extract_amounts(document):
    amounts = {}

    for line in document.get("text", "").splitlines():
        match = re.match(
            r"\s*([^|]+?)\s*\|\s*INR\s*([\d,]+)\s*\|\s*(month|year|once)\s*$",
            line,
            re.IGNORECASE
        )

        if match:
            name = match.group(1).strip().lower()
            amount = int(match.group(2).replace(",", ""))
            term = match.group(3).lower()

            if term == "month":
                amount *= 12

            amounts[name] = amount

    return amounts


def calculate_price(tables, question, task, agreement):
    if not agreement:
        return None

    now = parse_time(question["at"])

    quotes = [
        d for d in tables["documents"]
        if d.get("org") == question["org"]
        and d.get("room") == task["room"]
        and d.get("parent") == agreement["source"]
        and d.get("kind") == "quotation"
        and d.get("status") == "issued"
        and d.get("lot") == agreement["lot"]
        and d.get("at")
        and d.get("effective")
        and parse_time(d["at"]) <= now
        and parse_time(d["effective"]) <= now
        and (
            not d.get("access_ends")
            or now < parse_time(d["access_ends"])
        )
    ]

    valid = []

    for quote in quotes:
        letters = [
            m for m in tables["mail"]
            if m.get("org") == question["org"]
            and m.get("room") == task["room"]
            and m.get("sender") == agreement["sender"]
            and m.get("delivery") == "received"
            and quote["id"] in m.get("files", [])
            and parse_time(m.get("at")) is not None
            and parse_time(m["at"]) <= now
        ]

        if letters:
            letter = max(letters, key=lambda m: parse_time(m["at"]))
            valid.append((quote, letter))

    if not valid:
        return None

    quote, letter = max(
        valid,
        key=lambda pair: (
            pair[0]["revision"],
            parse_time(pair[1]["at"])
        )
    )

    amounts = extract_amounts(quote)

    annual = amounts.get("fleet", 0) + amounts.get("dispatch", 0)
    year_one = annual + amounts.get("mobilisation", 0)
    increase = annual - agreement["current"]

    ratio = 10000 * increase / agreement["current"]
    bps = int(ratio + 0.5) if ratio >= 0 else int(ratio - 0.5)

    return {
        "quote": quote["id"],
        "letter": letter["id"],
        "annual": annual,
        "increase": increase,
        "bps": bps,
        "year_one": year_one
    }


def prepare(tables):
    indexes = {}

    for name, rows in tables.items():
        by_id = {}

        for row in rows:
            if row.get("id"):
                by_id[row["id"]] = row

        indexes[name] = by_id

    return {
        "tables": tables,
        "indexes": indexes
    }


def calculate_approval(tables, question, task, price):
    if price is None:
        return None

    room = task.get("room")
    org = question.get("org")
    question_time = parse_time(question["at"])

    # Latest policy in this organisation and room.
    policies = [
        p for p in tables["policy"]
        if p.get("org") == org
        and p.get("room") == room
        and parse_time(p.get("at")) is not None
        and parse_time(p["at"]) <= question_time
    ]

    policy = max(
        policies,
        key=lambda p: parse_time(p["at"]),
        default=None
    )

    if policy is None:
        return None

    # Exact increase-rate comparison; do not use rounded bps.
    current = (
        next(
            (
                d for d in tables["documents"]
                if d.get("id") == task.get("source")
            ),
            {}
        )
    )

    # The current annual amount is supplied by the agreement result.
    # Reconstruct it from the quote increase and annual amount.
    current_amount = price["annual"] - price["increase"]

    over_limit = (
        price["increase"] * 10000
        > policy["max_bps"] * current_amount
        or price["year_one"] > policy["year_one_limit"]
    )

    quote_id = price["quote"]

    def latest_signoff(officer):
        records = [
            s for s in tables["signoffs"]
            if s.get("org") == org
            and s.get("room") == room
            and s.get("quote") == quote_id
            and s.get("by") == officer
            and parse_time(s.get("at")) is not None
            and parse_time(s["at"]) <= question_time
        ]

        return max(
            records,
            key=lambda s: parse_time(s["at"]),
            default=None
        )

    vp_vote = latest_signoff(policy["vp"])
    finance_vote = latest_signoff(policy["finance"])

    # Latest instruction by this policy's VP, linked to this task.
    instructions = [
        c for c in tables["chat"]
        if c.get("org") == org
        and c.get("room") == room
        and c.get("writer") == policy["vp"]
        and c.get("link") == task.get("id")
        and parse_time(c.get("at")) is not None
        and parse_time(c["at"]) <= question_time
    ]

    instruction = max(
        instructions,
        key=lambda c: parse_time(c["at"]),
        default=None
    )

    paused = False
    if instruction:
        paused = instruction.get("text", "").lower().startswith(
            "pause supplier contact"
        )

    finance_ok = (
        finance_vote is not None
        and finance_vote.get("decision") == "cleared"
    )

    if over_limit:
        vp_ok = (
            vp_vote is not None
            and vp_vote.get("decision") == "exception"
        )
    else:
        vp_ok = (
            vp_vote is not None
            and vp_vote.get("decision") in ("approved", "exception")
        )

    return {
        "instruction": instruction["id"] if instruction else None,
        "paused": paused,
        "policy": policy["id"],
        "vp": vp_vote["id"] if vp_vote else None,
        "finance": finance_vote["id"] if finance_vote else None,
        "over_limit": over_limit,
        "cleared": finance_ok and vp_ok
    }


def calculate_followup(tables, question, task, agreement):
    org = question["org"]
    room = task["room"]
    question_time = parse_time(question["at"])
    created = parse_time(task["at"])
    due = parse_time(task["due"])
    cutoff = parse_time(agreement["cutoff"])

    # Find the latest accepted handoff effective by question time.
    handoffs = [
        h for h in tables["handoffs"]
        if h.get("org") == org
        and h.get("room") == room
        and h.get("task") == task["id"]
        and h.get("status") == "accepted"
        and parse_time(h.get("at")) is not None
        and parse_time(h["at"]) <= question_time
    ]

    handoff = max(
        handoffs,
        key=lambda h: parse_time(h["at"]),
        default=None
    )

    owner = handoff["to"] if handoff else task["owner"]

    staff_by_email = {
        staff["email"]: staff
        for staff in tables["staff"]
        if staff.get("org") == org and staff.get("email")
    }

    def authorised_at(message_time, sender):
        sender_staff = staff_by_email.get(sender)
        if not sender_staff:
            return False
        if sender_staff.get("role") == "lead":
            return True

        earlier_handoffs = [
            h for h in handoffs
            if parse_time(h["at"]) <= message_time
        ]
        owner_at_send = max(
            earlier_handoffs,
            key=lambda h: parse_time(h["at"]),
            default=None
        )
        owner_id_at_send = (
            owner_at_send["to"] if owner_at_send else task["owner"]
        )
        return sender_staff.get("id") == owner_id_at_send

    qualifying = [
        m for m in tables["mail"]
        if m.get("org") == org
        and m.get("room") == room
        and m.get("to") == agreement["desk"]
        and m.get("delivery") == "delivered"
        and m.get("body", "").startswith(
            "HOLD " + agreement["lot"] + " / "
        )
        and parse_time(m.get("at")) is not None
        and created <= parse_time(m["at"]) < cutoff
        and parse_time(m["at"]) <= question_time
        and authorised_at(parse_time(m["at"]), m.get("sender"))
    ]

    receipt = min(
        qualifying,
        key=lambda m: parse_time(m["at"]),
        default=None
    )

    if receipt:
        state = "kept" if parse_time(receipt["at"]) <= due else "late"
    elif question_time >= cutoff:
        state = "expired"
    elif question_time > due:
        state = "overdue"
    else:
        state = "open"

    return {
        "owner": owner,
        "handoff": handoff["id"] if handoff else None,
        "due": parse_time(task["due"]).astimezone().isoformat(timespec="minutes"),
        "state": state,
        "receipt": receipt["id"] if receipt else None
    }


def calculate_next(tables, question, task, agreement, approval, followup):
    question_time = parse_time(question["at"])
    cutoff = parse_time(agreement["cutoff"])

    reminders = [
        r for r in tables["reminders"]
        if r.get("org") == question["org"]
        and r.get("room") == task["room"]
        and r.get("task") == task["id"]
        and parse_time(r.get("at")) is not None
        and parse_time(r["at"]) <= question_time
    ]

    ledger_row = max(
        reminders,
        key=lambda r: parse_time(r["at"]),
        default=None
    )

    ledger = ledger_row["id"] if ledger_row else None
    live = (
        ledger_row
        if ledger_row and ledger_row.get("status") == "open"
        else None
    )

    if followup["receipt"] is not None:
        action = "closed"
    elif question_time >= cutoff:
        action = "escalate"
    elif approval and approval["paused"]:
        action = "pause_contact"
    elif approval and approval["cleared"]:
        action = "review_price"
    else:
        action = "request_hold"

    finished = (
        followup["receipt"] is not None
        or question_time >= cutoff
    )

    if finished:
        return {
            "action": action,
            "reminder": "cancel" if live else "none",
            "ring": None,
            "ledger": ledger
        }

    desired_ring = (
        parse_time(task["due"]) - timedelta(minutes=15)
    ).astimezone(question_time.tzinfo)

    ring = desired_ring.isoformat(timespec="minutes")

    if live is None:
        reminder_action = "create"
    else:
        same_owner = live.get("owner") == followup["owner"]
        same_time = parse_time(live["due"]) == desired_ring

        reminder_action = (
            "keep" if same_owner and same_time else "replace"
        )

    return {
        "action": action,
        "reminder": reminder_action,
        "ring": ring,
        "ledger": ledger
    }



def answer(question, context):
    tables = context["tables"]
    question_time = parse_time(question["at"])

    empty = {
        "agreement": None,
        "price": None,
        "approval": None,
        "followup": None,
        "next": None
    }

    task = next(
        (
            r for r in tables["tasks"]
            if r.get("id") == question.get("task")
            and r.get("org") == question.get("org")
        ),
        None
    )

    if task is None:
        return empty

    access_records = [
        r for r in tables["access"]
        if r.get("org") == question["org"]
        and r.get("room") == task.get("room")
        and r.get("viewer") == question.get("viewer")
        and parse_time(r.get("at")) is not None
        and parse_time(r["at"]) <= question_time
    ]

    latest_access = max(
        access_records,
        key=lambda r: parse_time(r["at"]),
        default=None
    )

    if latest_access is None or latest_access.get("state") != "grant":
        return empty

    source = next(
        (
            d for d in tables["documents"]
            if d.get("id") == task.get("source")
            and d.get("org") == question["org"]
            and d.get("room") == task.get("room")
            and d.get("kind") == "agreement"
            and d.get("status") == "signed"
            and visible_by(d, question_time)
        ),
        None
    )

    if source is None:
        return empty

    document_text = source.get("text", "")

    lot_match = re.search(
        r"Schedule\s+([A-Z0-9-]+)",
        document_text,
        re.I
    )

    sender_match = re.search(
        r"Only offers from\s+(\S+)\s+count",
        document_text,
        re.I
    )

    desk_match = re.search(
        r"Write to\s+(\S+)\s+before",
        document_text,
        re.I
    )

    cutoff_match = re.search(
        r"before\s+(20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}[+-]\d{2}:\d{2})",
        document_text,
        re.I
    )

    if not all([lot_match, sender_match, desk_match, cutoff_match]):
        return empty

    series = {}

    for doc in tables["documents"]:
        if (
            doc.get("org") == question["org"]
            and doc.get("room") == task.get("room")
            and doc.get("parent") == source["id"]
            and doc.get("kind") == "amendment"
            and doc.get("status") == "signed"
            and doc.get("series")
            and visible_by(doc, question_time)
        ):
            key = doc["series"]

            if (
                key not in series
                or parse_time(doc["at"]) > parse_time(series[key]["at"])
            ):
                series[key] = doc

    riders = list(series.values())

    original = extract_amounts(source).get("fleet", 0)
    current = original

    for rider in riders:
        amounts = extract_amounts(rider)
        current += amounts.get("standby vehicles", 0)
        current -= amounts.get("service credit", 0)

    agreement = {
        "source": source["id"],
        "sender": sender_match.group(1),
        "riders": [r["id"] for r in riders],
        "lot": lot_match.group(1),
        "desk": desk_match.group(1),
        "cutoff": cutoff_match.group(1),
        "original": original,
        "current": current
    }

    price = calculate_price(tables, question, task, agreement)
    approval = calculate_approval(tables, question, task, price)
    followup = calculate_followup(tables, question, task, agreement)
    next_action = calculate_next(
        tables, question, task, agreement, approval, followup
    )
   

    agreement_output = dict(agreement)
    agreement_output.pop("sender", None)

    return {
        "agreement": agreement_output,
        "price": price,
        "approval": approval,
        "followup": followup,
        "next": next_action
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)

    cli.add_argument(
        "folder",
        type=Path,
        help="Directory containing questions.jsonl"
    )

    cli.add_argument(
        "--inspect",
        action="store_true",
        help="List counts and exit"
    )

    args = cli.parse_args()

    if args.inspect:
        for name in TABLES + ["questions"]:
            print(name, sum(1 for _ in read(args.folder, name)))

        print("Output fields", "q", *GROUPS)
        return

    context = prepare({
        name: list(read(args.folder, name))
        for name in TABLES
    })

    for q in read(args.folder, "questions"):
        result = answer(q, context)
        print(json.dumps(dict(result, q=q["id"]), allow_nan=False))


if __name__ == "__main__":
    main()
