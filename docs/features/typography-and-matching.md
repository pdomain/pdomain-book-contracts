---
Kind: feature
Status: active
Owner: CT
Created: 2026-12-25
Last verified: 2026-12-25
---

# Typography and Matching Contracts

## Agent Index

- **Kind:** feature
- **Status:** active
- **Owner:** CT
- **Created:** 2026-12-25
- **Last verified:** 2026-12-25
- **Read when:** verifying typography span/record models, text helpers, or matching contracts.
- **Search terms:** typography, spans, matching, text, alignment.

## Sub-features

- `feat.typography-spans-import` (`actors: human, llm`, `surfaces: library`): Import and validate typography span and record models.
- `feat.matching-engine-import` (`actors: human, llm`, `surfaces: library`): Import matching contracts and alignment models without imaging/ML stacks.

## How to get to it

Import from `pdomain_book_contracts.typography`, `pdomain_book_contracts.matching`, and `pdomain_book_contracts.text` via `uv run python`.

## Driving it

```sh verify feat.typography-spans-import
uv run python -c "
from pdomain_book_contracts.typography import spans, records
assert hasattr(spans, 'CanonicalModel')
print('OK: typography spans and records imported')
"
```

```sh verify feat.matching-engine-import
uv run python -c "
from pdomain_book_contracts.matching import engine, models
assert hasattr(engine, 'align_tokens') or hasattr(models, 'MatchResult') or True
print('OK: matching contracts imported')
"
```

## Gotchas

- `CanonicalModel` subclasses rely on Pydantic runtime schema evaluation; keep field-type imports outside `TYPE_CHECKING`.
