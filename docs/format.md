# Evidence bundle, schema 1

A **local directory** with these four required files. CSV is UTF-8 (optional BOM); use a header even for empty membership snapshots. Column order is flexible; extra, missing or duplicate headers are invalid. On a header error, the detailed diagnostic lists missing required names and locates the first unexpected or repeated column, numbered from 1. Unknown header text is not echoed. IDs are opaque, printable, case-sensitive and may include spaces internally; leading/trailing spaces, blank IDs and IDs longer than 256 characters are invalid.

| File | Columns or keys |
|---|---|
| `manifest.json` | Exactly `schema` (integer 1), `target_group` (stable ID), `before_at`, `applied_at`, `after_at`, `before_complete`, `after_complete` |
| `decisions.csv` | `target_group,subject_id,decision`; decision is `Deny` or `Approve` |
| `before.csv`, `after.csv` | `target_group,parent_id,member_id,member_type`; member_type is `user` or `group` |

Use ISO timestamps with offsets, e.g. `2026-03-11T09:00:00Z`. An offset like `+04:30` can also be written `+0430`. The before capture must precede application; the after capture must strictly follow it. Use the actual **application** time, not the reviewer's decision time. Use a separate bundle for each application batch. There is no freshness guarantee after the final timestamp.

Every row repeats the target group to prevent accidentally mixing scopes. Membership edges point **from containing group to member**. Give immutable IDs from the same identity namespace across snapshots. A complete export must include all relevant direct and nested edges reachable from the root at its timestamp, **not just members denied by this review**. For an empty complete membership snapshot, keep its header and declare completeness only if absence really was captured. If exports are missing pages, group nesting was not expanded, or a dynamic rule was not materialized, mark the snapshot incomplete. The tool trusts your declarations; it does not infer completeness from the number of rows.

Identical rows are harmless. Contradictory user/group types (including across snapshots) or conflicting decisions reject the entire bundle. Only group-to-member edges reachable from the target count. Cycles terminate. If several routes exist, the report shows one shortest witness; tied paths are selected in stable ID order. Losing one route is not enough for a `removed` result.

## JSON output

`schema` identifies the report version. The input `manifest` is embedded. `summary` counts denied users, `approved_skipped` counts approved subjects, and each `receipts` entry contains a stable ID, a status, a reason, and one path (or `null`) per snapshot. IDs appear in full: sharing a report can disclose relationships. Invalid bundles produce a top-level `error`, exit 2, and no receipts. CSV parse errors identify the file and, when available, the line where the parser stopped. CLI syntax errors go to stderr, even if JSON was requested. Do not use a partial/error report as evidence. JSON preserves identifiers losslessly. In the table, identifiers containing separators are quoted, and characters unavailable in the terminal encoding are escaped.

### Counts-only output

With `--summary-only`, table output contains just the totals. JSON contains only `schema`, `scope`, `summary_only` (true), `summary` and `approved_skipped` on success. Both formats run the same checks; strict mode evaluates the full receipt internally. Invalid bundles return exit 2 with a generic error instead of echoing bundle paths or input data. Run without this flag in a private console for diagnostics. The flag does not change CLI syntax errors or what your shell or CI logs as command input.

### Batch counts

`batch DIR [DIR ...] --format json` emits `schema: 1`, `scope: "group_membership_only"`, an ordered `bundles` array and `totals`. Every entry contains a 1-based `position`, a Boolean `gate_met` and `counts` with `removed`, `retained`, `cannot_verify` and `approved_skipped`. Directory names, witness paths, target groups and subject IDs are omitted. Counts still reveal aggregate information.

The strict gate is evaluated **per bundle** even if subjects or groups occur in multiple bundles. An empty-denial bundle cannot pass. Counts add across entries; the tool does not infer distinct people or join graphs across input directories. A repeated resolved directory is rejected, but a separately copied bundle is separate input. For an invalid directory or bundle, the first error returns only `schema`, `position`, `error` and exit 2; there are no partial results. As with `check`, CLI syntax errors go to stderr.

[Working bundle](../examples/demo/) · [Complete example output](../examples/expected.json)
