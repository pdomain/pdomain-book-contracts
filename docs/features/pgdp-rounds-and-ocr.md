---
Kind: feature
Status: active
Owner: CT
Created: 2026-12-25
Last verified: 2026-12-25
---

# PGDP Rounds, OCR Contracts, and Import Boundary

## Agent Index

- **Kind:** feature
- **Status:** active
- **Owner:** CT
- **Created:** 2026-12-25
- **Last verified:** 2026-12-25
- **Read when:** verifying PGDP round readers, OCR result contracts, or the torch-free import boundary.
- **Search terms:** pgdp, rounds, ocr, torch-free, import boundary.

## Sub-features

- `feat.torch-free-import` (`actors: human, llm`, `surfaces: library`): Importing `pdomain_book_contracts` loads no torch, PIL, cv2, or ML libraries.
- `feat.pgdp-and-ocr-import` (`actors: human, llm`, `surfaces: library`): Import PGDP round readers and OCR review contracts cleanly.

## How to get to it

Import `pdomain_book_contracts`, `pdomain_book_contracts.sources.pgdp`, and `pdomain_book_contracts.ocr` via `uv run python`.

## Driving it

```sh verify feat.torch-free-import
uv run python -c "
import sys
import pdomain_book_contracts
forbidden = {'torch', 'PIL', 'cv2', 'numpy', 'transformers'}
loaded = forbidden.intersection(sys.modules)
assert not loaded, f'Unexpected heavy imports: {loaded}'
print('OK: torch-free import verified')
"
```

```sh verify feat.pgdp-and-ocr-import
uv run python -c "
from pdomain_book_contracts.sources.pgdp import rounds
from pdomain_book_contracts.ocr import review
assert rounds is not None and review is not None
print('OK: PGDP rounds and OCR review imported')
"
```

## Gotchas

- Adding any imaging or ML dependency to `pyproject.toml` violates the package boundary and fails `tests/test_torch_free_import.py`.
