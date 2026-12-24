"""Read a single-scope evidence bundle; never query an identity provider."""
from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict, deque
from datetime import datetime
from pathlib import Path


class InputError(ValueError):
    """A receipt cannot be trusted for this bundle."""


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError(f"manifest.json: duplicate key {key!r}")
        result[key] = value
    return result


def _identifier(value):
    return (
        isinstance(value, str) and bool(value) and value == value.strip()
        and len(value) <= 256 and value.isprintable()
    )


def _manifest(root):
    path = root / "manifest.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)
    except InputError:
        raise
    except (ValueError, RecursionError) as exc:
        raise InputError(f"{path.name}: {exc}") from exc
    required = {"schema", "target_group", "before_at", "applied_at", "after_at",
                "before_complete", "after_complete"}
    if not isinstance(data, dict) or set(data) != required or type(data["schema"]) is not int or data["schema"] != 1:
        raise InputError("manifest.json: expected schema 1 with the exact keys in docs/format.md")
    if not _identifier(data["target_group"]):
        raise InputError("manifest.json: target_group must be a nonempty printable stable ID")
    for key in ("before_complete", "after_complete"):
        if type(data[key]) is not bool:
            raise InputError(f"manifest.json: {key} must be true or false")
    times = []
    for key in ("before_at", "applied_at", "after_at"):
        try:
            raw = data[key]
            if not isinstance(raw, str) or "T" not in raw:
                raise ValueError()
            # fromisoformat normalizes e.g. +04:75 into a different valid offset.
            suffix = raw.partition("T")[2]
            offset = re.search(r"[+-](\d{2})(?::?(\d{2}))?(?::?(\d{2})(?:[.,]\d+)?)?$", suffix, re.ASCII)
            if offset:
                hour, minute, second = offset.groups()
                if int(hour) > 23 or any(int(x or 0) > 59 for x in (minute, second)):
                    raise ValueError()
                # Python 3.10 only parses the extended spelling of UTC offsets.
                spelling = offset.group()
                if re.fullmatch(r"[+-][0-9]{4}(?:[0-9]{2})?", spelling):
                    normalized = f"{spelling[0]}{hour}:{minute}"
                    if second is not None:
                        normalized += f":{second}"
                    raw = raw[:-len(spelling)] + normalized
            instant = datetime.fromisoformat(raw[:-1] + "+00:00" if raw.endswith("Z") else raw)
            if instant.utcoffset() is None:
                raise ValueError()
            times.append(instant)
        except ValueError:
            raise InputError(f"manifest.json: {key} needs an ISO datetime with timezone") from None
    if not times[0] < times[1] < times[2]:
        raise InputError("manifest.json: require before_at < applied_at < after_at")
    return data


def _validate_header(name, header, fields):
    if not header:
        raise InputError(f"{name}: missing CSV header: expected {','.join(fields)}")
    seen = set()
    issues = []
    for index, label in enumerate(header, 1):
        if label not in fields:
            if not issues:
                issues.append(f"unexpected header at column {index}")
        elif label in seen:
            if not issues:
                issues.append(f"column {index} repeats {label}")
        else:
            seen.add(label)
    missing = [field for field in fields if field not in seen]
    if missing:
        issues.append("missing required columns: " + ", ".join(missing))
    if issues:
        raise InputError(f"{name}: " + "; ".join(issues))


def _rows(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        table = csv.DictReader(stream, strict=True)
        try:
            _validate_header(path.name, table.fieldnames, fields)
            for row in table:
                context = f"{path.name}:{table.line_num}"
                if None in row:
                    raise InputError(f"{context}: extra field at column {len(fields) + 1}")
                for column, field in enumerate(table.fieldnames, 1):
                    if row[field] is None or row[field] == "":
                        raise InputError(f"{context}: column {column} ({field}): missing field")
                    if not _identifier(row[field]):
                        raise InputError(f"{context}: column {column} ({field}): invalid field")
                yield table.line_num, row
        except csv.Error as exc:
            # csv.DictReader doesn't always update its own line counter on error.
            raise InputError(f"{path.name}:{table.reader.line_num}: invalid CSV: {exc}") from exc
        except UnicodeError as exc:
            raise InputError(f"{path.name}: expected UTF-8 CSV: {exc}") from exc


def _set_type(registry, key, kind, context):
    if registry.setdefault(key, kind) != kind:
        raise InputError(f"{context}: cannot verify; ID conflicts across user/group types")


def _snapshot(path, target, types):
    children = defaultdict(set)
    for line, r in _rows(path, ("target_group", "parent_id", "member_id", "member_type")):
        context = f"{path.name}:{line}"
        if r["target_group"] != target:
            raise InputError(f"{context}: target_group does not match manifest")
        kind, parent, child = r["member_type"], r["parent_id"], r["member_id"]
        if kind not in ("user", "group"):
            raise InputError(f"{context}: member_type must be user or group")
        _set_type(types, parent, "group", context)
        _set_type(types, child, kind, context)
        children[parent].add((child, kind))

    # One predecessor per reachable vertex: cycle-safe, shortest known path.
    parents = {target: None}
    pending = deque([target])
    while pending:
        parent = pending.popleft()
        for child, kind in sorted(children.get(parent, ())):
            if child not in parents:
                parents[child] = parent
                if kind == "group":
                    pending.append(child)
    return parents


def _path(parents, user):
    if user not in parents:
        return None
    result = []
    node = user
    while node is not None:
        result.append(node)
        node = parents[node]
    return result[::-1]


def check(root: Path):
    meta = _manifest(root)
    target = meta["target_group"]
    types = {target: "group"}
    decisions = {}
    for line, r in _rows(root / "decisions.csv", ("target_group", "subject_id", "decision")):
        context = f"decisions.csv:{line}"
        if r["target_group"] != target:
            raise InputError(f"{context}: target_group does not match manifest")
        user, decision = r["subject_id"], r["decision"]
        if decision not in ("Deny", "Approve"):
            raise InputError(f"{context}: decision must be Deny or Approve")
        _set_type(types, user, "user", context)
        if decisions.setdefault(user, decision) != decision:
            raise InputError(f"{context}: cannot verify; conflicting decisions for subject_id")
    before = _snapshot(root / "before.csv", target, types)
    after = _snapshot(root / "after.csv", target, types)
    receipts = []
    for user in sorted(k for k, v in decisions.items() if v == "Deny"):
        old, new = _path(before, user), _path(after, user)
        if new is not None:
            status, why = "retained", "member_observed_after"
        elif not meta["after_complete"]:
            status, why = "cannot_verify", "after_coverage_incomplete"
        elif old is None:
            status, why = "cannot_verify", "no_before_membership_observed"
        elif not meta["before_complete"]:
            status, why = "cannot_verify", "before_coverage_incomplete"
        else:
            status, why = "removed", "present_before_absent_from_complete_after"
        receipts.append(dict(subject_id=user, status=status, reason=why, before_path=old, after_path=new))
    counts = Counter(r["status"] for r in receipts)
    return {
        "schema": 1, "scope": "group_membership_only", "manifest": meta,
        "summary": {s: counts[s] for s in ("removed", "retained", "cannot_verify")},
        "approved_skipped": sum(d == "Approve" for d in decisions.values()), "receipts": receipts,
    }
