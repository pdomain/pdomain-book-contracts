from __future__ import annotations

import json
from typing import TYPE_CHECKING

from pdomain_book_contracts.matching import (
    ArtifactRange,
    MatchContinuationReference,
    MatchDocument,
    MatchGraph,
    MatchLine,
    MatchOperation,
    MatchOperationKind,
    MatchPage,
    MatchPolicy,
    MatchRelation,
    MatchRelationKind,
    MatchToken,
    canonical_relation_path_bytes,
    match_documents,
)
from pdomain_book_contracts.matching import engine as matching_engine
from pdomain_book_contracts.matching import pgdp_bounded as matching_pgdp_bounded
from pdomain_book_contracts.matching.pgdp_bounded import match_pgdp_documents_bounded
from pdomain_book_contracts.typography.normalization import (
    ComparisonView,
    build_comparison_view,
)

if TYPE_CHECKING:
    import pytest


def _multiline_doc(prefix: str, lines: tuple[tuple[str, ...], ...]) -> MatchDocument:
    match_lines: list[MatchLine] = []
    token_index = 0
    for line_index, words in enumerate(lines):
        tokens = tuple(
            MatchToken(token_id=f"{prefix}{token_index + offset}", text=word)
            for offset, word in enumerate(words)
        )
        token_index += len(words)
        match_lines.append(
            MatchLine(line_id=f"{prefix}-line-{line_index}", tokens=tokens)
        )
    return MatchDocument(
        document_id=prefix,
        pages=(MatchPage(page_id=f"{prefix}-page", lines=tuple(match_lines)),),
    )


def _policy() -> MatchPolicy:
    return MatchPolicy(
        policy_id="perf-regression",
        version="1",
        low_margin_threshold=0.5,
        max_merge_size=2,
        max_state_count=10_000,
        max_transition_count=100_000,
        max_grapheme_state_count=100_000,
        max_grapheme_work_count=10_000_000,
    )


def _artifact_range(
    artifact_id: str,
    byte_start: int,
    byte_end: int,
    grapheme_start: int,
    grapheme_end: int,
) -> ArtifactRange:
    return ArtifactRange(
        artifact_id=artifact_id,
        artifact_sha256="a" * 64,
        byte_start=byte_start,
        byte_end=byte_end,
        grapheme_start=grapheme_start,
        grapheme_end=grapheme_end,
    )


def _path(relations: tuple[MatchRelation, ...]) -> matching_engine._Path:
    return matching_engine._Path(
        total_cost=0.0,
        relations=relations,
        relation_ids=tuple(relation.relation_id or "" for relation in relations),
    )


def test_match_documents_avoids_json_dumps_in_dp_and_bounds_comparison_views(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = _multiline_doc(
        "s",
        (
            ("“We", "return", "before"),
            ("nightfall,”", "extra", "said"),
            ("woollen", "cloak", "courtyard."),
        ),
    )
    target = _multiline_doc(
        "t",
        (
            ('"We', "re", "turn", "before"),
            ("nightfall,”", "said"),
            ("woolen", "cloak", "court", "yard."),
        ),
    )
    policy = _policy()

    dp_depth = 0
    dp_json_dumps_calls = 0
    retain_calls = 0
    retain_partial_calls = 0
    comparison_view_calls = 0

    real_dumps = json.dumps
    real_retain = matching_engine._retain_path
    real_retain_partial = matching_engine._retain_partial_path
    real_build_view = matching_engine.build_comparison_view

    def counted_dumps(
        obj: object,
        *,
        skipkeys: bool = False,
        ensure_ascii: bool = True,
        check_circular: bool = True,
        allow_nan: bool = True,
        indent: int | str | None = None,
        separators: tuple[str, str] | None = None,
        sort_keys: bool = False,
    ) -> str:
        nonlocal dp_json_dumps_calls
        if dp_depth > 0:
            dp_json_dumps_calls += 1
        return real_dumps(
            obj,
            skipkeys=skipkeys,
            ensure_ascii=ensure_ascii,
            check_circular=check_circular,
            allow_nan=allow_nan,
            indent=indent,
            separators=separators,
            sort_keys=sort_keys,
        )

    def wrapped_retain(
        paths: list[matching_engine._Path],
        candidate: matching_engine._Path,
        *,
        relation_key_cache: dict[str, matching_engine._RelationTieBreakKey],
    ) -> None:
        nonlocal dp_depth, retain_calls
        retain_calls += 1
        dp_depth += 1
        try:
            real_retain(paths, candidate, relation_key_cache=relation_key_cache)
        finally:
            dp_depth -= 1

    def wrapped_retain_partial(
        best_partials: list[tuple[tuple[int, int], matching_engine._Path]],
        state: tuple[int, int],
        path: matching_engine._Path,
        relation_key_cache: dict[str, matching_engine._RelationTieBreakKey],
    ) -> None:
        nonlocal dp_depth, retain_partial_calls
        retain_partial_calls += 1
        dp_depth += 1
        try:
            real_retain_partial(best_partials, state, path, relation_key_cache)
        finally:
            dp_depth -= 1

    def counted_build_view(
        source_text: str,
        *,
        small_caps_ranges: tuple[tuple[int, int], ...] = (),
        casefold_all: bool = False,
        letter_spaced_ranges: tuple[tuple[int, int], ...] = (),
    ) -> ComparisonView:
        nonlocal comparison_view_calls
        comparison_view_calls += 1
        return real_build_view(
            source_text,
            small_caps_ranges=small_caps_ranges,
            casefold_all=casefold_all,
            letter_spaced_ranges=letter_spaced_ranges,
        )

    monkeypatch.setattr(json, "dumps", counted_dumps)
    monkeypatch.setattr(matching_engine, "_retain_path", wrapped_retain)
    monkeypatch.setattr(matching_engine, "_retain_partial_path", wrapped_retain_partial)
    monkeypatch.setattr(matching_engine, "build_comparison_view", counted_build_view)

    first = match_documents(source, target, policy=policy)
    first_view_calls = comparison_view_calls
    second = match_documents(source, target, policy=policy)

    assert retain_calls > 100
    assert retain_partial_calls > 100
    assert dp_json_dumps_calls == 0

    source_tokens = tuple(
        token for page in source.pages for line in page.lines for token in line.tokens
    )
    target_tokens = tuple(
        token for page in target.pages for line in page.lines for token in line.tokens
    )
    unique_candidates = {
        "".join(token.text for token in tokens[index : index + size])
        for tokens in (source_tokens, target_tokens)
        for index in range(len(tokens))
        for size in range(1, min(policy.max_merge_size, len(tokens) - index) + 1)
    }
    assert 0 < first_view_calls <= len(unique_candidates)
    assert comparison_view_calls == first_view_calls * 2
    assert first.to_json_bytes() == second.to_json_bytes()
    assert MatchGraph.from_json_bytes(first.to_json_bytes()) == first


def test_tuple_tie_break_matches_canonical_relation_path_bytes() -> None:
    short_op = MatchOperation(
        kind=MatchOperationKind.MATCH,
        source_grapheme_range=(0, 1),
        target_grapheme_range=(0, 1),
    )
    long_op = MatchOperation(
        kind=MatchOperationKind.MATCH,
        source_grapheme_range=(0, 10),
        target_grapheme_range=(0, 10),
    )
    second_op = MatchOperation(
        kind=MatchOperationKind.SUBSTITUTION,
        source_grapheme_range=(1, 2),
        target_grapheme_range=(1, 2),
    )
    tenth_op = MatchOperation(
        kind=MatchOperationKind.SUBSTITUTION,
        source_grapheme_range=(10, 11),
        target_grapheme_range=(10, 11),
    )

    rel_one_short = MatchRelation(
        kind=MatchRelationKind.ONE_TO_ONE,
        source_token_ids=("s0",),
        target_token_ids=("t0",),
        operations=(short_op,),
    )
    rel_one_long = MatchRelation(
        kind=MatchRelationKind.ONE_TO_ONE,
        source_token_ids=("s0",),
        target_token_ids=("t0",),
        operations=(long_op,),
    )
    rel_one_two_ops = MatchRelation(
        kind=MatchRelationKind.ONE_TO_ONE,
        source_token_ids=("s0",),
        target_token_ids=("t0",),
        operations=(short_op, second_op),
    )
    rel_one_ten_ops = MatchRelation(
        kind=MatchRelationKind.ONE_TO_ONE,
        source_token_ids=("s0",),
        target_token_ids=("t0",),
        operations=(short_op, tenth_op),
    )
    rel_one_alt_id = MatchRelation(
        kind=MatchRelationKind.ONE_TO_ONE,
        source_token_ids=("s1",),
        target_token_ids=("t1",),
        operations=(short_op,),
        source_comparison=build_comparison_view("a", casefold_all=True),
        target_comparison=build_comparison_view("A", casefold_all=True),
    )
    rel_source_only = MatchRelation(
        kind=MatchRelationKind.SOURCE_ONLY,
        source_token_ids=("s0",),
        target_token_ids=(),
        operations=(
            MatchOperation(
                kind=MatchOperationKind.SOURCE_ONLY_DELETION,
                source_grapheme_range=(0, 2),
                target_grapheme_range=(0, 0),
            ),
        ),
    )
    rel_target_only = MatchRelation(
        kind=MatchRelationKind.TARGET_ONLY,
        source_token_ids=(),
        target_token_ids=("t0",),
        operations=(
            MatchOperation(
                kind=MatchOperationKind.TARGET_ONLY_INSERTION,
                source_grapheme_range=(0, 0),
                target_grapheme_range=(0, 2),
            ),
        ),
    )
    left_id, right_id = "s0", "s1"
    ref_a = MatchContinuationReference(
        continuation_id='c-"a"',
        evidence_artifact_id="art-1",
        evidence_artifact_path="continuations/a.json",
        evidence_sha256="b" * 64,
        decision="preserve_punctuation",
        left_fragment_token_id=left_id,
        right_fragment_token_id=right_id,
        left_fragment_text="a",
        right_fragment_text="b",
        left_fragment_grapheme_ranges=(_artifact_range("art-1", 0, 1, 0, 1),),
        right_fragment_grapheme_ranges=(_artifact_range("art-1", 1, 2, 1, 2),),
        relation_source_token_ids=(left_id, right_id),
        relation_target_token_ids=("t0",),
    )
    ref_b = MatchContinuationReference(
        continuation_id='c-"a" ',
        evidence_artifact_id="art-10",
        evidence_artifact_path="continuations/b.json",
        evidence_sha256="c" * 64,
        decision="preserve_punctuation",
        left_fragment_token_id=left_id,
        right_fragment_token_id=right_id,
        left_fragment_text="a",
        right_fragment_text="b",
        left_fragment_grapheme_ranges=(_artifact_range("art-10", 0, 10, 0, 10),),
        right_fragment_grapheme_ranges=(_artifact_range("art-10", 10, 11, 10, 11),),
        relation_source_token_ids=(left_id, right_id),
        relation_target_token_ids=("t0",),
    )
    rel_with_ref_a = MatchRelation(
        kind=MatchRelationKind.SOURCES_TO_ONE,
        source_token_ids=("s0", "s1"),
        target_token_ids=("t0",),
        operations=(short_op,),
        continuation_references=(ref_a,),
    )
    rel_with_ref_b = MatchRelation(
        kind=MatchRelationKind.SOURCES_TO_ONE,
        source_token_ids=("s0", "s1"),
        target_token_ids=("t0",),
        operations=(short_op,),
        continuation_references=(ref_b,),
    )
    rel_with_two_refs = MatchRelation(
        kind=MatchRelationKind.SOURCES_TO_ONE,
        source_token_ids=("s0", "s1"),
        target_token_ids=("t0",),
        operations=(short_op,),
        continuation_references=(ref_a, ref_b),
    )

    candidates = (
        _path(()),
        _path((rel_one_short,)),
        _path((rel_one_short, rel_one_alt_id)),
        _path((rel_one_long,)),
        _path((rel_one_two_ops,)),
        _path((rel_one_ten_ops,)),
        _path((rel_one_alt_id,)),
        _path((rel_source_only,)),
        _path((rel_target_only,)),
        _path((rel_with_ref_a,)),
        _path((rel_with_ref_b,)),
        _path((rel_with_two_refs,)),
    )

    cache: dict[str, matching_engine._RelationTieBreakKey] = {}
    for left in candidates:
        left_bytes = canonical_relation_path_bytes(left.relations)
        for right in candidates:
            right_bytes = canonical_relation_path_bytes(right.relations)
            assert matching_engine._path_tie_break_is_less(left, right, cache) == (
                left_bytes < right_bytes
            )


def test_bounded_anchor_reuses_comparison_view_once_per_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    words = tuple(f"word-{index:02d}" for index in range(9))
    source = _multiline_doc("f2", (words,))
    target = _multiline_doc("p3", (words,))
    calls = 0
    real_build_view = matching_pgdp_bounded.build_comparison_view

    def counted_build_view(
        source_text: str,
        *,
        small_caps_ranges: tuple[tuple[int, int], ...] = (),
        casefold_all: bool = False,
        letter_spaced_ranges: tuple[tuple[int, int], ...] = (),
    ) -> ComparisonView:
        nonlocal calls
        calls += 1
        return real_build_view(
            source_text,
            small_caps_ranges=small_caps_ranges,
            casefold_all=casefold_all,
            letter_spaced_ranges=letter_spaced_ranges,
        )

    monkeypatch.setattr(
        matching_pgdp_bounded, "build_comparison_view", counted_build_view
    )
    result = match_pgdp_documents_bounded(
        source=source, target=target, policy=_policy()
    )

    assert result.graph.accepted
    assert calls == len(words)
