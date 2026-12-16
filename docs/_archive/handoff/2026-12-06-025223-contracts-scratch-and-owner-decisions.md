---
kind: archive
status: retired
created_at: "2026-12-06T02:52:23Z"
owner: "CT"
branch: "master"
scope: "contracts-resume-2026-12-05"
worktree: "/mnt/work/projects/pdomain/pdomain-book-contracts"
base_commit: "091a2dc"
handoff_reason: "stopping"
host: "codex"
created: "2026-12-06T02:52:23Z"
last_verified: "2026-12-16"
---

# Contracts scratch setup and owner decisions

> **Retired — superseded by `docs/handoff/2026-12-06-124753-contracts-owner-close-up.md`.**

The successor is now the [archived owner close-up handoff](2026-12-06-124753-contracts-owner-close-up.md).

## Goal

Resume the word-style contracts workstream, route verification through scratch,
and give the owner the module and alignment decisions.

## Done

Local master has scratch routing in `c745c29` and the worktree hook in
`091a2dc`. Scratch-wrapped `just ci` exited 0 with 1,337 tests and 97 percent
coverage. A disposable worktree inherited `.env.just` and passed 13 hook tests.
The worktree was removed.

The feature branch passed 314 focused alignment tests. Direct replay confirmed
that both aligners rejected seeds 18 and 128 for overlapping token source
ranges, seeds 80 and 243 for descending runner-up target ranges, and seeds 92
and 154 for descending runner-up source ranges.

The decision draft proposes ten ownership statements and a PGDP page-matching
split. All eleven PlantUML pictures rendered.

## Not yet done

The owner still needs to approve the charters and decide how to integrate the
feature branch. Crop byte equality still depends on source-data replay evidence.
The alignment investigation did not change the public contract.

## Failed approaches

Exception equality in the oracle suite records shared behavior. Each of the six
failures also needed direct replay to show which result invariant failed.

## Key decisions

Recommend rejecting a grapheme split across OCR tokens before exporting crop
coordinates. Handle runner-up coordinate projection separately. Keep the
existing import paths if the owner approves the page-matching split. The
proposed split alone leaves matching above the Sprawl source ceiling.

## Current state

Master contains the two build commits. The feature worktree at `226f2fa` retains
its pre-existing unstaged handoff edit and both active handoff files. Sprawl
reports the missing pytest timeout, test budget overage, and matching source
ceiling in observe mode.

## Pointers

- `scripts/with-build-scratch`
- `scripts/copy-build-scratch-env`
- `tests/test_worktree_hook.py`
- `.worktrees/word-style-classifier/docs/handoff/2026-12-06-014841-word-style-alignment-investigation.md`
- `/mnt/work/projects/pdomain/docs/coordination/2026-12-05-resume/decisions/rs-contracts.md`
- `/mnt/work/projects/pdomain/docs/coordination/2026-12-05-resume/status/rs-contracts.json`

## Resume steps

Confirm crop replay status and the integration decision with the coordinator.
If the owner approves a contract change, add regressions for the six inputs
and their two projection failure modes before changing either path. Use the
decision draft to trace source files, shims and tests before any approved split.

## Setup & warnings

Set `BUILD_SCRATCH_ROOT` to `/mnt/build-scratch`, check memory and `/tmp`
space, and get a coordinator slot before a full gate. The older feature worktree
needs a manual `TMPDIR` and pytest `--basetemp` until it contains scratch
routing. Owner approval is required for integration, changing Sprawl ownership,
accepting findings, or retiring the old handoff. Keep the work local.
