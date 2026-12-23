# Gone from the export. Gone from the group?

Read the same membership rows twice. Only the after snapshot’s coverage changes. Predict which denials still have enough evidence.

From the repository root, use Python 3.10+. No install or account needed.

Both examples use the shipped synthetic fixtures. On Windows, use `py -3` if `python` is unavailable; on Unix, `python3` also works.

## 1. Complete after snapshot

All nested edges were captured.

```sh
python -m reviewreceipt check examples/demo
```

<details><summary>Reveal the result</summary>

User-01 has a before path and is absent from the complete after snapshot. User-02 lost a direct edge but is still present through shift-b.

```text
ReviewReceipt | target group: finance-read
Scope: group membership only
removed        user-01 | present_before_absent_from_complete_after | before: finance-read > user-01
retained       user-02 | member_observed_after | after: finance-read > shift-b > user-02
cannot_verify  user-03 | no_before_membership_observed | no observed path
removed=1 | retained=1 | cannot_verify=1 | approved_skipped=1
```

Exit code: **0**.

</details>

## 2. Partial after snapshot

Same rows; after_complete is false.

```sh
python -m reviewreceipt check examples/partial-after
```

<details><summary>Reveal the result</summary>

Now absence cannot establish that user-01 left. The observed path to user-02 still establishes membership even with a partial snapshot.

```text
ReviewReceipt | target group: finance-read
Scope: group membership only
cannot_verify  user-01 | after_coverage_incomplete | before: finance-read > user-01
retained       user-02 | member_observed_after | after: finance-read > shift-b > user-02
cannot_verify  user-03 | after_coverage_incomplete | no observed path
removed=0 | retained=1 | cannot_verify=2 | approved_skipped=1
```

Exit code: **0**.

</details>

## What this does not prove

A group membership receipt is not a claim about application access. A complete snapshot is an input promise, not something this tool can observe.

## Try it on your own evidence

Review the retained witness path before accepting remediation. Mark incomplete exports partial instead of reporting a removal.

[View the first input](../examples/demo/manifest.json) · [Full CLI instructions](../README.md)
