---
kind: archive
status: retired
created_at: "2026-12-06T12:47:53Z"
owner: "CT"
branch: "master"
scope: "contracts-resume-2026-12-05"
worktree: "/mnt/work/projects/pdomain/pdomain-book-contracts"
base_commit: "dd3ab3306bf407868ed96291790cff7438d7377d"
supersedes: "2026-12-06-025223-contracts-scratch-and-owner-decisions.md"
handoff_reason: "user_requested"
host: "codex"
created: "2026-12-06T12:47:53Z"
last_verified: "2026-12-16"
---

# Contracts owner close-up

> **Retired — current operational state is in [Current state](../../context/current-state.md) and pending owner decisions are in [Intent map](../../context/intent-map.md).**

## Goal

Preserve the verified scratch setup, alignment investigation, and owner proposals
when the pdomain sessions close.

## Done

Scratch routing `c745c29` and the worktree hook `091a2dc` are on local master.
Scratch-wrapped CI passed 1,337 tests at 97 percent coverage. A disposable
worktree inherited `.env.just` and passed all 13 hook tests. It was removed.
The feature branch passed 314 focused alignment tests. Both implementations
produced 294 equal serialized results and six equal validation failures in
the 300 seeded comparisons.

The ten module charters and the PGDP page-matching charter passed readability
verification. All eleven diagrams rendered. Source-data reported that its
disk-backed replay matched all 12,221 byte spans and 288 cached pages.

## Not yet done

Feature integration and charter adoption await owner approval. Alignment
behavior remains unchanged. Source-data last reported that its pilot manifest
was still pending. No contracts gate or slot request is active.

## Failed approaches

The oracle suite counts equal exceptions as equivalent. Direct replay showed
that seeds 18 and 128 fail on overlapping token source ranges, 80 and 243 fail
on descending runner-up target ranges, and 92 and 154 fail on descending
runner-up source ranges.

## Key decisions

The owner still needs to decide feature integration, module charters, and
retirement of earlier handoffs. Sprawl remains in observe mode. The shared
tests exceed their 616-line budget at 713 lines. The proposed page-matching
split alone leaves matching above the 4,000-line source ceiling.

## Current state

- `/mnt/work/projects/pdomain/pdomain-book-contracts` was clean on `master`
  at `dd3ab3306bf407868ed96291790cff7438d7377d` before this handoff commit.
- `/mnt/work/projects/pdomain/pdomain-book-contracts/.worktrees/word-style-classifier`
  remains on `feat/word-style-classifier` at `226f2fada3651d780cee6740362349963ccf9bcc`.
  Its pre-existing unstaged handoff edit remains in that worktree. It was
  outside the verified build changes and was left uncommitted.
- The two migration worktrees remain registered at `eb1f8aa`
  for `migration/agent-practices-consumer08` and `f5db68d` for
  `migrate/agentic-docs-batch11`.

## Pointers

- `docs/handoff/2026-12-06-025223-contracts-scratch-and-owner-decisions.md`
- `.worktrees/word-style-classifier/docs/handoff/2026-12-06-014841-word-style-alignment-investigation.md`
- `/mnt/work/projects/pdomain/docs/coordination/2026-12-05-resume/decisions/rs-contracts.md`
- `/mnt/work/projects/pdomain/docs/coordination/2026-12-05-resume/status/rs-contracts.json`

## Resume steps

Wait for owner authorization to resume. Select this handoff by filename.
Check both branch heads and the feature worktree's existing edit. If the
owner approves integration, reconcile the diverged branches and arrange
verification through the coordinator. If the owner approves alignment work,
test split-grapheme ownership and runner-up projection separately.

## Setup & warnings

Use disk-backed scratch for future checks. Get a coordinator slot and check
memory and system temp space before a full gate. Keep earlier handoffs until
the owner approves retirement.
