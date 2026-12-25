# ReviewReceipt

<picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/review-receipt-still.png"><img src="docs/media/review-receipt-motion.svg" width="580" alt="ReviewReceipt: the direct link disappears, but user-02 remains through shift-b."></picture>

[Read this example step by step](docs/walkthrough.md) · [Animated GIF](docs/media/review-receipt.gif) · [Still image](docs/media/review-receipt-still.png)

**Did a denied user actually leave the reviewed group?** Compare a completed access review with two local membership snapshots and get a receipt for each denial. Python 3.10+; no token, network connection, or third-party runtime package.

**[Walk through two cases: Gone from the export. Gone from the group?](docs/walkthrough.md)** Predict each result, then reveal the real CLI output. For the offline browser version, open `docs/index.html` from the downloaded project.

A direct membership can disappear while a nested membership remains:

```text
Before: finance-read
        |-- user-01
        |-- user-02
        +-- shift-b
            +-- user-02

After:  finance-read
        +-- shift-b
            +-- user-02    <- still a member

user-01: removed         user-02: retained
```

A decision is not evidence of removal. [Microsoft's Entra access-review FAQ](https://learn.microsoft.com/en-us/entra/id-governance/access-reviews-faqs) describes the gap between submitting and applying decisions and the nested-membership case. ReviewReceipt checks **observed group membership**, not a person's effective access to an application.

## Try it in 30 seconds

Download and extract the source, open a terminal **inside the project folder**, then:

```console
python -m reviewreceipt check examples/demo
```

On macOS/Linux, use `python3` if `python` is unavailable. On Windows, `py -3` also works. The demo uses invented IDs. Expected final line:

```text
removed=1 | retained=1 | cannot_verify=1 | approved_skipped=1
```

The output names the witness: `finance-read > shift-b > user-02`. `user-03` has no before evidence, so absence afterward is **not** reported as a removal. Inspect the whole [expected JSON](examples/expected.json).

## Bring your own local evidence

1. Copy [examples/demo](examples/demo/) into a private directory outside this repository. Use **one** target group, stable user/group IDs, and one application batch.
2. Fill in the review decisions and the two snapshots [as described here](docs/format.md). Set snapshot completeness to `false` when unsure. Use only data you are allowed to process; don't attach private reports to public issues.
3. Run `python -m reviewreceipt check path/to/bundle --format json`. For automation, add `--strict`; redirect standard output if you need to keep a receipt. Reports contain the input IDs and may be sensitive.

| Result | What it means | What to do |
|---|---|---|
| `removed` | A before path exists; no after path exists in the declared-complete scope; both snapshots are declared complete. | Keep the receipt with its input snapshots. |
| `retained` | At least one supplied path still reaches the denied user after application, even if a snapshot is partial. | Review the printed direct or nested path with the group owner. |
| `cannot_verify` | No positive after path and insufficient evidence of removal. | Check capture coverage, group scope, and the before snapshot. |

An observed after path is enough to flag current membership; `retained` does not claim a grant was uninterrupted. A removed result does not prove the denial *caused* the change. Type collisions, conflicting decisions, missing files, wrong scope and invalid chronology invalidate the entire bundle rather than produce a misleading receipt.

**Exit codes:** 0 = report produced; 1 = strict gate not met (unresolved or retained denial, or no denial); 2 = invalid input/command. A non-strict 0 does **not** mean every denial was removed.

### Keep evidence out of CI output

Add `--summary-only` when a job needs counts but should not print group names, subject IDs, paths or timestamps from the bundle:

```console
python -m reviewreceipt check examples/demo --strict --summary-only
```

The demo prints the same four totals shown above and exits 1 because some denials lack removal evidence. Use `--format json` for machine-readable counts. Summary mode does not change the strict gate or replace a full receipt. Check whether aggregate counts are appropriate for your audience before sharing them.

## Gate several reviews in one job

Keep one directory per review group and application batch. To check several in one invocation without exposing their names or member IDs:

```console
python -m reviewreceipt batch examples/demo examples/partial-after --strict
```

The first input is `Bundle 1`, the second is `Bundle 2`. Each gets its own counts and strict result; a clean group cannot mask another group's unresolved denials or lack of denials. The example exits 1. For JSON use `--format json`. Without `--strict`, valid inputs return 0 even when a gate is not met.

A malformed input invalidates the whole batch: exit 2, its position, and no partial totals. Run `check` privately on that directory for details. Totals count decisions across bundles, not unique people. Your shell or CI may still log the command arguments.

## Install or contribute

No installation is required for the source quick start. Optional installation into your active virtual environment: `python -m pip install .`; then `reviewreceipt check examples/demo`. Installing from source normally needs build tools (`setuptools>=61` and `wheel`); the wheel itself has no runtime dependencies. Windows and Linux CI run the same tests:

```console
python -m unittest discover -s tests -v
```

[Format and limits](docs/format.md) · [Changelog](CHANGELOG.md) · [Release checklist](docs/release.md)

**Not a connector or an Entra product.** Inputs use a small normalized format, not untouched vendor CSV headers. It does not query environments, change memberships, verify the truth of a completeness declaration, resolve dynamic/policy rules, evaluate roles or invalidate active sessions. Use it for a point-in-time check of one group graph, not tenant-wide certification.
