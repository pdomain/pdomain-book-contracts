---
Kind: feature
Status: active
Owner: CT
Created: 2026-12-25
Last verified: 2026-12-25
---

# Geometry and Layout Contracts

## Agent Index

- **Kind:** feature
- **Status:** active
- **Owner:** CT
- **Created:** 2026-12-25
- **Last verified:** 2026-12-25
- **Read when:** verifying geometry, layout region, or annotation vocabulary contracts.
- **Search terms:** geometry, bounding box, point, layout, annotation.

## Sub-features

- `feat.geometry-bbox-roundtrip` (`actors: human, llm`, `surfaces: library`): Construct and serialize/deserialize `BoundingBox` and `Point` contracts.
- `feat.layout-region-contract` (`actors: human, llm`, `surfaces: library`): Construct `LayoutRegion` contracts with validated coordinates.

## How to get to it

Import directly from `pdomain_book_contracts.geometry` and `pdomain_book_contracts.layout` in Python (`uv run python`).

## Driving it

```sh verify feat.geometry-bbox-roundtrip
uv run python -c "
from pdomain_book_contracts.geometry.bounding_box import BoundingBox
from pdomain_book_contracts.geometry.point import Point
p1 = Point(10, 20)
p2 = Point(110, 220)
b = BoundingBox(p1, p2)
assert b.width == 100 and b.height == 200
assert p1.x == 10 and p1.y == 20
print('OK:', b, p1)
"
```

```sh verify feat.layout-region-contract
uv run python -c "
from pdomain_book_contracts.layout import types as layout_types
assert hasattr(layout_types, 'LayoutRegion')
print('OK: LayoutRegion available')
"
```

## Gotchas

- `BoundingBox` image-refinement methods require an external `ImageOpsProvider` registration; `pdomain-book-contracts` itself has no imaging or ML dependencies.
