---
name: verify-app
description: Layer 3 runtime verification for pdomain-book-contracts library surfaces (geometry/layout, typography/matching, PGDP rounds/OCR, and torch-free import boundary).
---

# Verify `pdomain-book-contracts`

Runtime verification for the pure-Python `pdomain-book-contracts` library. This complements `agent-verify` Stop-hook static checks by executing real public API round-trips in an isolated scratch directory.

## Launch

This repository ships a pure-Python library with no daemon or GUI server. Build and run directly through `uv`:

```sh
uv sync --locked --all-groups
```

All verification runs use an isolated scratch directory (`SCRATCH_DIR`, `EVIDENCE_DIR`, `TMPDIR`) created by `scripts/verify_features.py`.

## Doctor

Check prerequisites before running feature proofs:

```sh
uv --version
just --version
agent-practice-docs status
uv run python -c "import pdomain_book_contracts; print(pdomain_book_contracts.__version__)"
```

## Drive

Run all deterministic feature proofs declared in `docs/features/*.md`:

```sh
just verify-features --strict-coverage
```

List discovered `feat.<id>` proofs without running them:

```sh
uv run python scripts/verify_features.py --list
```

Run a single feature file or sub-feature ID:

```sh
uv run python scripts/verify_features.py --filter feat.geometry-bbox-roundtrip
```

## Evidence

`scripts/verify_features.py` writes per-feature transcripts and a summary JSON to `EVIDENCE_DIR` (default: `/tmp/verify-pdomain-book-contracts-<timestamp>/`).

- `Pass`: command exited 0 and produced expected output.
- `Fail`: command exited non-zero; transcript saved in `EVIDENCE_DIR`.
- `Unrun (<reason>)`: marked `manual` or `judgment` in the feature doc, or skipped by filter.

## Live install

Inapplicable: `pdomain-book-contracts` is a pure-Python library consumed as a dependency by `pdomain-*` packages and has no live host install, systemd unit, or desktop plugin surface.

## Cleanup

`scripts/verify_features.py` cleans its per-proof `SCRATCH_DIR` automatically while preserving `EVIDENCE_DIR`. Remove old evidence directories when no longer needed:

```sh
rm -rf /tmp/verify-pdomain-book-contracts-*
```

## Helpers

- `scripts/verify_features.py`: Parses `` ```sh verify feat.<id> `` blocks from `docs/features/*.md`, runs each in an isolated scratch directory with `REPO_ROOT`, `SCRATCH_DIR`, `EVIDENCE_DIR`, and `TMPDIR` exported, and reports Pass/Fail/Manual/Judgment counts.

## Feature-to-Source Map

| Feature doc | Source paths |
| --- | --- |
| `docs/features/geometry-and-layout.md` | `pdomain_book_contracts/geometry/**`, `pdomain_book_contracts/layout/**`, `pdomain_book_contracts/annotation/**` |
| `docs/features/typography-and-matching.md` | `pdomain_book_contracts/typography/**`, `pdomain_book_contracts/matching/**`, `pdomain_book_contracts/text/**` |
| `docs/features/pgdp-rounds-and-ocr.md` | `pdomain_book_contracts/sources/**`, `pdomain_book_contracts/ocr/**`, `pdomain_book_contracts/licensing.py` |
