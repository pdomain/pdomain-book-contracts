---
Kind: process
Status: active
Owner: CT
Created: 2026-09-02
Last verified: 2026-12-16
---

# Current state

## Agent Index

- **Kind:** process
- **Status:** active
- **Owner:** CT
- **Created:** 2026-09-02
- **Last verified:** 2026-12-16
- **Read when:** starting repository work or checking current operational
  status.
- **Search terms:** current state, coverage floor, remaining work, sprawl, scratch.

## What matters now

The package holds the shared contracts. The layout and the dependency
boundary start at the
[architecture overview](../architecture/00-overview.md).

Build and verification follow Agent Practice standards:

- `just test` routes pytest through `scripts/with-build-scratch` with a 60-second
  per-test timeout (`pytest-timeout`) and a 95 percent branch coverage floor.
- `just install-worktree-hook` configures `scripts/copy-build-scratch-env` so new
  worktrees inherit the ignored `.env.just`.
- `_wait-cpu` gates `test`, `typecheck`, `check`, `ci`, and `ci-slow` when
  `wait-for-cpu` is installed on `PATH`.
- `just ci` runs `agent-practice-docs check --strict` and
  `agent-practice-sprawl --strict` (currently in `observe` mode).

## In-flight work

Open work is the [roadmap](../plans/roadmap.md). No issue is open. The coverage
floor is in place, which closed
[Extracted code left its coverage gate behind](../issues/2026-09-02-contracts-code-left-its-coverage-gate-behind.md).

The Dec 6 session handoffs for `contracts-resume-2026-12-05` are retired to
`docs/_archive/handoff/`. Their pending owner decisions live in the
[intent map](intent-map.md).

The index of issues is
[docs/issues/README.md](../issues/README.md).

## Test health

On 2026-12-16, `just ci` passed 1,337 tests with 96.92 percent branch coverage
on Python 3.13 (the 1,324 baseline contract tests plus 13 worktree-hook tests
in `tests/test_worktree_hook.py`). This package's suite was run; the
`pdomain-book-tools` suite was not.

On 2026-11-13, the earlier baseline at `1b1605a` passed 1,324 tests with 96.92
percent branch coverage using `uv run pytest -n auto --cov`.

## Earlier test measurements

On 2026-11-06, `uv run pytest` collected 34 tests in `tests/`. They passed.
On 2026-11-12, before this merge, the collector listed 79 tests, and `uv run pytest` exited 0.

On 2026-11-10, `make test` on `feat/coverage-floor` ran 1,323 tests in `tests/` on Python 3.13. They passed and measured 96.92 percent with branch coverage.

`just test` runs `uv run pytest -n auto --cov`. `pyproject.toml` sets the floor at 95 percent, so the command fails below that.

The earlier 79-test suite covered the 34 tests, plus layout text hints, F2 structure, and the PGDP matching adapters. The merged suite covers behaviour in every module. The earlier 34 cover:

- the import boundary
- the package version
- bounding-box image-op dispatch
- annotation vocabularies
- region-role mapping
- review metadata

## Current risks

Coverage can fall from 96.92 percent to the 95 percent floor without a failure.

Agent Practice Sprawl runs in `observe` mode and reports 12 non-blocking fail
findings plus 10 empty module charters. Shared `tests` is at 713 lines against
a 616-line budget. `pdomain_book_contracts.matching` (5,910 lines) and
`pdomain_book_contracts.typography` (3,107 lines) exceed module ceilings. Eight
functions in `sources/pgdp/f2/` and `typography/` exceed cyclomatic or line
hard limits. Resolving charters, splits, or budgets requires owner decisions
recorded in the [intent map](intent-map.md).

`BoundingBox.contains_point` now raises `ValueError` when the point and the box
are in different coordinate systems. The `pdomain-book-tools` test
`test_bounding_box_contains_point` passes a pixel point to a normalized box, so
it will fail once that repository takes this change.

`Point` now rejects NaN, so a saved document with a NaN coordinate fails to load.

This pass did not re-run the `pdomain-book-tools` suite.

The consumer failure is a recorded integration risk, not a newly verified
failure in that repository. The [geometry architecture](../architecture/geometry-and-validation.md)
describes the shipped behavior. The [roadmap](../plans/roadmap.md) keeps the
consumer follow-up and all unfinished work.
