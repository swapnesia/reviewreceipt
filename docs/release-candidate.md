# ReviewReceipt 0.1.0 · local release candidate

Did denied membership actually disappear?

Distinguish removal from a retained nested membership and incomplete evidence. This is not proof of application access.

## Included in this candidate

- Reject malformed UTC offset components instead of silently normalizing the recorded time. Invalid manifests identify the timestamp field; no receipt is emitted.
- For missing, invalid or extra CSV row fields, report the filename, row and offending column, not the rejected cell value.

The older features and fixes from the saved source package are included; see the [changelog](../CHANGELOG.md). The two maintenance behaviors above were reimplemented against that package. This is not a byte-identical reconstruction of earlier unpublished commits.

[Run two synthetic cases](walkthrough.md) · [Compatibility and input contract](format.md) · [MIT license](../LICENSE)

No GitHub tag, release or registry upload was created by this build. The version here denotes the first publication candidate, not a previous public release.
