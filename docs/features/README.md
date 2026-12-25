---
Kind: process
Status: active
Owner: CT
Created: 2026-12-25
Last verified: 2026-12-25
---

# Features — pdomain-book-contracts

## Agent Index

- **Kind:** process
- **Status:** active
- **Owner:** CT
- **Created:** 2026-12-25
- **Last verified:** 2026-12-25
- **Read when:** verifying public library surfaces of `pdomain-book-contracts`.
- **Search terms:** features, verify-app, contracts, library surfaces.

## Feature Index

| Feature | Actors | Surfaces | Description |
| --- | --- | --- | --- |
| [geometry-and-layout.md](geometry-and-layout.md) | `human`, `llm` | `library` | Bounding boxes, points, layout regions, and annotation vocabularies |
| [typography-and-matching.md](typography-and-matching.md) | `human`, `llm` | `library` | Typography spans/records, text normalization, and token matching |
| [pgdp-rounds-and-ocr.md](pgdp-rounds-and-ocr.md) | `human`, `llm` | `library` | PGDP round readers, OCR result contracts, and torch-free import boundary |

## Coverage

`partial — seeded; unmapped surfaces: deep schema migration edge cases and exhaustive matching heuristics (covered by unit test suite in tests/).`
