"""Decide whether a cutover handoff's open items have been resolved."""

import argparse
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
import sys


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError("timestamps must include a UTC offset")
    parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    if parsed.utcoffset() is None:
        raise ValueError("timestamps must include a UTC offset")
    return parsed.astimezone(timezone.utc)


def unique_keys(pairs):
    document = {}
    for key, value in pairs:
        if key in document:
            raise ValueError(f"duplicate JSON key: {key}")
        document[key] = value
    return document


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)


def same_value(first, second):
    return type(first) is type(second) and first == second


def assess(handoff, followup):
    handed_off = timestamp(handoff["evaluated_at"])
    evaluated = timestamp(followup["evaluated_at"])
    if evaluated <= handed_off:
        raise ValueError("follow-up report must be newer than the handoff")
    items = handoff["open_items"]
    checks = followup["checks"]
    if not isinstance(items, list) or not isinstance(checks, dict) or not checks:
        raise ValueError("handoff needs an open-items list and follow-up needs baseline checks")

    original = {}
    for item in items:
        name = item["check"]
        if not isinstance(name, str) or not name.strip() or name in original:
            raise ValueError("handoff check names must be unique nonblank strings")
        if item["status"] not in ("fail", "pending"):
            raise ValueError("handoff open items must be fail or pending")
        original[name] = item
    initial_statuses = {item["status"] for item in original.values()}
    if handoff["outcome"] != recovery_status(initial_statuses):
        raise ValueError("handoff outcome conflicts with its open-item statuses")

    for name, check in checks.items():
        if (not name.strip() or check["status"] not in ("pass", "fail", "pending")
                or not isinstance(check["reason"], str)):
            raise ValueError("invalid follow-up check name, status, or reason")
        if check["status"] == "pass":
            observed_at = timestamp(check["observed_at"])
            if observed_at > evaluated or not same_value(check["expected"], check["observed"]):
                raise ValueError(f"{name}: passing evidence conflicts with its timestamp or baseline")
    if followup["outcome"] != recovery_status({check["status"] for check in checks.values()}):
        raise ValueError("follow-up outcome conflicts with its check statuses")

    open_items, resolved = [], []
    for name in sorted(original.keys() | checks.keys()):
        prior = original.get(name)
        check = checks.get(name)
        if check is None:
            open_items.append({"check": name, "reason": "Check missing from follow-up",
                               "expected": prior["expected"], "observed": None, "observed_at": None})
            continue
        evidence = {"check": name, **{key: check[key] for key in ("expected", "observed", "observed_at")}}
        if prior is not None and not same_value(prior["expected"], check["expected"]):
            reason = "Follow-up baseline differs from the handoff"
        elif check["status"] != "pass":
            reason = check["reason"]
        elif prior is None:
            continue
        else:
            prior_at = timestamp(prior["observed_at"]) if prior["observed_at"] is not None else handed_off
            if timestamp(check["observed_at"]) <= max(handed_off, prior_at):
                reason = "No passing observation newer than the handoff and previous evidence"
            else:
                resolved.append(evidence)
                continue
        open_items.append({**evidence, "reason": reason})

    return {
        "status": "open" if open_items else "ready_to_close",
        "handoff_at": handed_off.isoformat(), "followup_at": evaluated.isoformat(),
        "open_items": open_items, "resolved_items": resolved,
    }


def recovery_status(statuses):
    if "fail" in statuses:
        return "incomplete"
    return "pending" if "pending" in statuses else "recovered"


def markdown_text(value):
    return "".join("\\" + char if char in "\\`*_{}[]~|" else char
                   for char in escape(" ".join(value.split()), quote=False))


def markdown(report):
    label = "OPEN" if report["status"] == "open" else "READY TO CLOSE"
    lines = ["# Network cutover closeout", "", f"**{label}**", "",
             f"- Handoff: {report['handoff_at']}", f"- Follow-up: {report['followup_at']}", "",
             "## Open items", ""]
    if not report["open_items"]:
        lines.append("No open items.")
    for item in report["open_items"]:
        expected = markdown_text(json.dumps(item["expected"]))
        observed = markdown_text(json.dumps(item["observed"]))
        lines.append(f"- **{markdown_text(item['check'])}**. {markdown_text(item['reason'])}. "
                     f"Expected {expected}, observed {observed}.")
    lines.extend(["", "## Resolved items", ""])
    for item in report["resolved_items"]:
        value = markdown_text(json.dumps(item["observed"]))
        observed_at = timestamp(item["observed_at"]).isoformat()
        lines.append(f"- **{markdown_text(item['check'])}**. Observed {value} at {observed_at}.")
    if not report["resolved_items"]:
        lines.append("No items resolved.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--handoff", type=Path, required=True)
    parser.add_argument("--followup", type=Path, required=True)
    parser.add_argument("--format", choices=("json", "markdown"), default="markdown")
    args = parser.parse_args(argv)
    try:
        report = assess(read_json(args.handoff), read_json(args.followup))
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        print(f"Invalid closeout input: {exc}", file=sys.stderr)
        return 2
    print(markdown(report) if args.format == "markdown" else json.dumps(report, indent=2))
    return int(report["status"] == "open")


if __name__ == "__main__":
    sys.exit(main())
