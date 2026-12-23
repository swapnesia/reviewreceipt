# Maintainer release checklist

1. From a clean checkout run `python -m unittest discover -s tests -v` and try the README example.
2. Build a Python wheel with `python -m pip wheel --no-deps --wheel-dir dist .`. Install that wheel in a fresh virtual environment and check `reviewreceipt --version` and the demo again.
3. Verify all bundled records are synthetic; do not add local receipts, personal IDs, tokens, logs or account settings. Confirm the intended owner and the inclusion of the MIT LICENSE before publishing.
4. Set repository description to **Offline CLI for verifying access-review denials against direct and nested group membership snapshots.** Suggested topics: `access-review`, `iam`, `identity-governance`, `audit`, `access-control`, `python-cli`.
5. After tests and owner approval, create a GitHub release for `v0.1.0`, attach the wheel and use the changelog as release notes. Avoid claiming service certification or live GitHub CI results until verified.
