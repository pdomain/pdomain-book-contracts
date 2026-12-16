---
Kind: process
Status: active
Owner: CT
Created: 2026-11-06
Last verified: 2026-12-16
---

# Issues

## Agent Index

- **Kind:** process
- **Status:** active
- **Owner:** CT
- **Created:** 2026-11-06
- **Last verified:** 2026-12-16
- **Read when:** looking up open work in this repository.
- **Search terms:** issues, remaining work, coverage floor.

## No issues are open

The coverage floor is on master. The issue that tracked it is retired.

## Resolved

- `just test` now enforces a 95 percent coverage floor. The tests here do not
  replace the `pdomain-book-tools` suite. That suite exercises these contracts.
  It does not measure their coverage.
  [Extracted code left its coverage gate behind](2026-09-02-contracts-code-left-its-coverage-gate-behind.md).

Shipped behavior starts at the [architecture overview](../architecture/00-overview.md).

Other open work is the [roadmap](../plans/roadmap.md).
