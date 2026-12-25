# Changelog

## 0.3.0

- Check multiple independent review bundles in one counts-only table or JSON report with `batch`. Each bundle must satisfy its own strict gate; an invalid or repeated directory produces no partial report. The single-bundle `check` command is unchanged.

## 0.2.2

- CSV header errors now list missing required names and identify the first unexpected or repeated column by position without echoing unknown header text. Counts-only errors remain generic.

## 0.2.1

- Make the bundle-error regression test independent of how Windows renders paths. Command behavior is unchanged.

## 0.2.0

- Add `check --summary-only` for counts without IDs, membership paths or manifest details. Bundle errors omit input details in this mode; default reports and strict exit codes are unchanged.

## 0.1.1

- Normalize compact UTC offsets such as +0430 before parsing so Python 3.10 and newer agree. Keep rejecting malformed offset minutes and seconds rather than silently correcting them.

## 0.1.0 · initial release candidate

- Reject malformed UTC offset components instead of silently normalizing the recorded time. Invalid manifests identify the timestamp field; no receipt is emitted.
- For missing, invalid or extra CSV row fields, report the filename, row and offending column, not the rejected cell value.

- Validate one denied-membership review batch against two local timestamped snapshots.
- Print an explicit observed path, including group nesting; distinguish removal, retained membership, and evidence gaps.
- Export JSON evidence or gate workflows with a conservative exit status.
- Include a synthetic demo and tested examples. No credentials, network or tenant changes.
- Identify malformed CSVs by file and line, and keep table output usable on consoles with limited character encodings.
