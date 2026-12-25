"""Counts-only batch view; each bundle remains an independent review scope."""

from .core import InputError, check


def gate_met(summary):
    """Require at least one denial and positive removal evidence for all."""
    return summary["removed"] > 0 and summary["retained"] == summary["cannot_verify"] == 0


class BatchError(ValueError):
    def __init__(self, position, message):
        self.position = position
        super().__init__(message)


def check_many(bundles):
    rows = []
    seen = set()
    totals = dict.fromkeys(("removed", "retained", "cannot_verify", "approved_skipped"), 0)
    for position, directory in enumerate(bundles, start=1):
        try:
            where = directory.resolve(strict=True)
        except (OSError, RuntimeError):
            raise BatchError(position, "Cannot read bundle.") from None
        if where in seen:
            raise BatchError(position, "This directory was already supplied.")
        seen.add(where)
        try:
            report = check(where)
        except (InputError, OSError):
            # Even a failed bundle can contain sensitive paths, header text or IDs.
            raise BatchError(position, "Cannot verify bundle. Run check privately for details.") from None
        counts = {**report["summary"], "approved_skipped": report["approved_skipped"]}
        rows.append({"position": position, "gate_met": gate_met(counts), "counts": counts})
        for key, count in counts.items():
            totals[key] += count
        del report  # Keep only counts between bundles.
    return {"schema": 1, "scope": "group_membership_only", "bundles": rows, "totals": totals}
