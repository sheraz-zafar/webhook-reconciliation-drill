"""Compare a synthetic webhook ledger to an independent provider snapshot."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent


def require(value, message):
    if not value:
        raise ValueError(message)


def identifier(value):
    require(isinstance(value, str) and bool(value.strip()), "expected a nonempty ID")
    return value


def cents(value):
    require(type(value) is int and value > 0, "expected positive integer cents")
    return value


def reconcile(events, snapshot):
    seen_events, seen_facts = {}, {}
    actual, expected = Counter(), Counter()
    duplicates = 0
    # The two inputs intentionally use different shapes: event deliveries vs.
    # normalized provider facts. Snapshot observations never write the ledger.
    for event in events:
        event_id = identifier(event["event_id"])
        if event_id in seen_events:
            require(event == seen_events[event_id], "event ID reused with different data")
            duplicates += 1
            continue
        seen_events[event_id] = event
        kind = event["kind"]
        require(kind in ("capture", "refund"), "unknown event kind")
        payment = identifier(event["payment_id"])
        fact = (kind, identifier(event["operation_id"]))
        amount = cents(event["amount_cents"])
        payload = (payment, amount)
        if fact in seen_facts:
            require(payload == seen_facts[fact], "operation ID reused with different data")
            duplicates += 1
            continue
        seen_facts[fact] = payload
        actual[payment] += amount if kind == "capture" else -amount

    snapshot_facts = {}
    for status in snapshot:
        payment = identifier(status["payment_id"])
        require(payment not in expected, "duplicate payment in provider snapshot")
        expected[payment] = 0
        for field, kind, direction in (("captures", "capture", 1), ("refunds", "refund", -1)):
            for operation, amount in status[field].items():
                fact = (kind, identifier(operation))
                require(fact not in snapshot_facts, "duplicate operation in provider snapshot")
                snapshot_facts[fact] = (payment, cents(amount))
                expected[payment] += direction * amount

    missing = sorted(snapshot_facts.keys() - seen_facts.keys())
    unexpected = sorted(seen_facts.keys() - snapshot_facts.keys())
    conflicts = sorted(
        key for key in snapshot_facts.keys() & seen_facts.keys()
        if snapshot_facts[key] != seen_facts[key]
    )
    differences = [
        {"payment_id": key, "webhook_cents": actual[key], "provider_cents": expected[key],
         "delta_cents": actual[key] - expected[key]}
        for key in sorted(actual.keys() | expected.keys()) if actual[key] != expected[key]
    ]
    return {
        "ok": not (missing or unexpected or conflicts or differences),
        "duplicates_ignored": duplicates,
        "webhook_cents": sum(actual.values()),
        "provider_cents": sum(expected.values()),
        "missing_operations": missing,
        "unexpected_operations": unexpected,
        "conflicting_operations": conflicts,
        "payment_differences": differences,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("events", nargs="?", type=Path, default=ROOT / "webhook-delivered.json")
    parser.add_argument("snapshot", nargs="?", type=Path, default=ROOT / "provider-snapshot.json")
    args = parser.parse_args(argv)
    try:
        result = reconcile(
            json.loads(args.events.read_text(encoding="utf-8")),
            json.loads(args.snapshot.read_text(encoding="utf-8")),
        )
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        print(f"Invalid drill input: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
