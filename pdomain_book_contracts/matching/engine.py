"""Bounded deterministic matching over immutable physical token documents."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from json.encoder import encode_basestring
from typing import TYPE_CHECKING

from pdomain_book_contracts.matching.models import (
    MatchAlternative,
    MatchComparisonNormalization,
    MatchContinuationReference,
    MatchDocument,
    MatchGraph,
    MatchOperation,
    MatchOperationKind,
    MatchPolicy,
    MatchQuarantineReason,
    MatchRelation,
    MatchRelationKind,
    MatchSearchEvidence,
    MatchSearchPathEvidence,
    MatchTieBreakRule,
    MatchToken,
    continuation_reference_matches_document_side,
)
from pdomain_book_contracts.matching.pgdp_continuations import (
    PgdpContinuation,
    PgdpContinuationDecision,
    build_pgdp_surface_document,
)
from pdomain_book_contracts.typography.normalization import (
    ComparisonView,
    build_comparison_view,
)
from pdomain_book_contracts.typography.spans import split_graphemes

if TYPE_CHECKING:
    from pdomain_book_contracts.matching.models import ArtifactRange


_ArtifactRangeKey = tuple[bytes, str, str, str, str, str]
_ContinuationRefKey = tuple[
    bytes,
    bytes,
    bytes,
    bytes,
    str,
    tuple[_ArtifactRangeKey, ...],
    bytes,
    bytes,
    tuple[bytes, ...],
    tuple[bytes, ...],
    tuple[_ArtifactRangeKey, ...],
    bytes,
    bytes,
]
_MatchOpKey = tuple[str, str, str]
_RelationTieBreakKey = tuple[
    tuple[_ContinuationRefKey, ...],
    str,
    tuple[_MatchOpKey, ...],
    str,
]
_ARTIFACT_RANGE_END: _ArtifactRangeKey = (b"]", "", "", "", "", "")
_CONTINUATION_REF_END: _ContinuationRefKey = (
    b"]",
    b"",
    b"",
    b"",
    "",
    (),
    b"",
    b"",
    (),
    (),
    (),
    b"",
    b"",
)
_MATCH_OP_END: _MatchOpKey = ("~", "", "")


@dataclass(frozen=True)
class _Path:
    """One complete-or-partial monotonic path retained by the dynamic program."""

    total_cost: float
    relations: tuple[MatchRelation, ...]
    relation_ids: tuple[str, ...] = ()


@dataclass
class _GraphemeSearchUsage:
    """Mutable local-DP accounting and per-call caches scoped to one match."""

    largest_state_need: int = 0
    required_work_count: int = 0
    comparison_views: dict[str, ComparisonView] = field(default_factory=dict)


class _GraphemeStateLimitExceededError(Exception):
    """Signal that a relation-local grapheme DP would exceed its policy bound."""


@dataclass(frozen=True)
class _ContinuationInput:
    """Validated PGDP adapter data kept outside the source-neutral graph model."""

    continuation_id: str
    evidence_artifact_id: str
    evidence_artifact_path: str
    evidence_sha256: str
    decision: str
    logical_text: str
    left_fragment_token_id: str
    right_fragment_token_id: str
    left_fragment_text: str
    right_fragment_text: str
    left_fragment_grapheme_ranges: tuple[ArtifactRange, ...]
    right_fragment_grapheme_ranges: tuple[ArtifactRange, ...]


def match_documents(
    source_document: MatchDocument,
    target_document: MatchDocument,
    *,
    policy: MatchPolicy,
    pgdp_continuations: tuple[PgdpContinuation, ...] = (),
) -> MatchGraph:
    """Match two token documents without changing either document or its IDs.

    The bounded search retains two paths at each monotonic token-index state.
    A resource cap returns a complete but quarantined fallback, rather than a
    partially searched result or an accepted greedy path.
    """
    _validate_tie_break_rule(policy)
    continuation_inputs, continuation_reasons, continuation_warnings = (
        _continuation_inputs(pgdp_continuations)
    )
    source_document, source_surface_reasons, source_surface_warnings = (
        _surface_document_for_continuations(source_document, pgdp_continuations)
    )
    target_document, target_surface_reasons, target_surface_warnings = (
        _surface_document_for_continuations(target_document, pgdp_continuations)
    )
    continuation_reasons = _unique_reasons(
        (*continuation_reasons, *source_surface_reasons, *target_surface_reasons)
    )
    continuation_warnings = (
        *continuation_warnings,
        *source_surface_warnings,
        *target_surface_warnings,
    )
    source_tokens = _ordered_tokens(source_document)
    target_tokens = _ordered_tokens(target_document)
    cells: dict[tuple[int, int], list[_Path]] = {(0, 0): [_Path(0.0, (), ())]}
    relation_key_cache: dict[str, _RelationTieBreakKey] = {}
    state_count = 1
    state_iteration_count = 0
    transition_count = 0
    state_exhausted = False
    transition_exhausted = False
    grapheme_state_exhausted = False
    grapheme_usage = _GraphemeSearchUsage()
    source_count = len(source_tokens)
    target_count = len(target_tokens)

    for source_index in range(source_count + 1):
        for target_index in range(target_count + 1):
            current = tuple(cells.get((source_index, target_index), ()))
            if not current:
                continue
            state_iteration_count += 1
            for path in current:
                try:
                    transitions = _transitions(
                        source_tokens,
                        target_tokens,
                        source_index=source_index,
                        target_index=target_index,
                        policy=policy,
                        continuation_inputs=continuation_inputs,
                        grapheme_usage=grapheme_usage,
                    )
                except _GraphemeStateLimitExceededError:
                    grapheme_state_exhausted = True
                    break
                for relation, cost, next_state in transitions:
                    if transition_count >= policy.max_transition_count:
                        transition_exhausted = True
                        break
                    transition_count += 1
                    if next_state not in cells:
                        if state_count >= policy.max_state_count:
                            state_exhausted = True
                            break
                        cells[next_state] = []
                        state_count += 1
                    _retain_path(
                        cells[next_state],
                        _extend_path(path, relation, cost),
                        relation_key_cache=relation_key_cache,
                    )
                if state_exhausted or transition_exhausted or grapheme_state_exhausted:
                    break
            if state_exhausted or transition_exhausted or grapheme_state_exhausted:
                break
        if state_exhausted or transition_exhausted or grapheme_state_exhausted:
            break

    complete = tuple(cells.get((source_count, target_count), ()))
    search_evidence = _search_evidence(
        cells,
        source_token_count=source_count,
        target_token_count=target_count,
        state_count=state_count,
        state_iteration_count=state_iteration_count,
        transition_count=transition_count,
        grapheme_state_count=grapheme_usage.largest_state_need,
        grapheme_work_count=grapheme_usage.required_work_count,
        policy=policy,
        relation_key_cache=relation_key_cache,
    )
    if state_exhausted or transition_exhausted or grapheme_state_exhausted:
        reasons = _exhaustion_reasons(
            state_exhausted=state_exhausted,
            transition_exhausted=transition_exhausted,
            grapheme_state_exhausted=grapheme_state_exhausted,
        )
        if complete:
            return _graph_from_paths(
                source_document,
                target_document,
                policy=policy,
                best=complete[0],
                runner_up=complete[1] if len(complete) > 1 else None,
                quarantine_reasons=(*reasons, *continuation_reasons),
                continuation_inputs=continuation_inputs,
                search_evidence=search_evidence,
                warnings=(
                    f"bounded matcher stopped after {state_count} states and {transition_count} transitions",
                    *continuation_warnings,
                ),
            )
        return _quarantined_fallback(
            source_document,
            target_document,
            policy=policy,
            source_tokens=source_tokens,
            target_tokens=target_tokens,
            reasons=reasons,
            state_count=state_count,
            transition_count=transition_count,
            search_evidence=search_evidence,
            continuation_reasons=continuation_reasons,
            continuation_warnings=continuation_warnings,
            continuation_inputs=continuation_inputs,
        )

    if not complete:
        return _quarantined_fallback(
            source_document,
            target_document,
            policy=policy,
            source_tokens=source_tokens,
            target_tokens=target_tokens,
            reasons=(MatchQuarantineReason.TRANSITION_LIMIT_EXHAUSTED,),
            state_count=state_count,
            transition_count=transition_count,
            search_evidence=search_evidence,
            continuation_reasons=continuation_reasons,
            continuation_warnings=continuation_warnings,
            continuation_inputs=continuation_inputs,
        )

    best = complete[0]
    runner_up = complete[1] if len(complete) > 1 else None
    return _graph_from_paths(
        source_document,
        target_document,
        policy=policy,
        best=best,
        runner_up=runner_up,
        quarantine_reasons=continuation_reasons,
        continuation_inputs=continuation_inputs,
        search_evidence=search_evidence,
        warnings=(
            f"bounded matcher evaluated {state_count} states and {transition_count} transitions",
            *continuation_warnings,
        ),
    )


def _ordered_tokens(document: MatchDocument) -> tuple[MatchToken, ...]:
    """Return the immutable tokens in declared physical reading order."""
    return tuple(
        token for page in document.pages for line in page.lines for token in line.tokens
    )


def _transitions(
    source_tokens: tuple[MatchToken, ...],
    target_tokens: tuple[MatchToken, ...],
    *,
    source_index: int,
    target_index: int,
    policy: MatchPolicy,
    continuation_inputs: tuple[_ContinuationInput, ...],
    grapheme_usage: _GraphemeSearchUsage,
) -> tuple[tuple[MatchRelation, float, tuple[int, int]], ...]:
    """Return every bounded monotonic relation from one token-index state."""
    transitions: list[tuple[MatchRelation, float, tuple[int, int]]] = []
    source_remaining = len(source_tokens) - source_index
    target_remaining = len(target_tokens) - target_index
    if source_remaining and target_remaining:
        relation, cost = _paired_relation(
            (source_tokens[source_index],),
            (target_tokens[target_index],),
            policy=policy,
            continuation_inputs=continuation_inputs,
            grapheme_usage=grapheme_usage,
        )
        transitions.append((relation, cost, (source_index + 1, target_index + 1)))
        for target_size in range(2, min(policy.max_merge_size, target_remaining) + 1):
            relation, cost = _paired_relation(
                (source_tokens[source_index],),
                target_tokens[target_index : target_index + target_size],
                policy=policy,
                continuation_inputs=continuation_inputs,
                grapheme_usage=grapheme_usage,
            )
            transitions.append(
                (relation, cost, (source_index + 1, target_index + target_size))
            )
        for source_size in range(2, min(policy.max_merge_size, source_remaining) + 1):
            relation, cost = _paired_relation(
                source_tokens[source_index : source_index + source_size],
                (target_tokens[target_index],),
                policy=policy,
                continuation_inputs=continuation_inputs,
                grapheme_usage=grapheme_usage,
            )
            transitions.append(
                (relation, cost, (source_index + source_size, target_index + 1))
            )
    if source_remaining:
        token = source_tokens[source_index]
        transitions.append(
            (
                _source_only_relation(token),
                len(split_graphemes(token.text)) * policy.source_only_cost,
                (source_index + 1, target_index),
            )
        )
    if target_remaining:
        token = target_tokens[target_index]
        transitions.append(
            (
                _target_only_relation(token),
                len(split_graphemes(token.text)) * policy.target_only_cost,
                (source_index, target_index + 1),
            )
        )
    return tuple(transitions)


def _paired_relation(
    source_tokens: tuple[MatchToken, ...],
    target_tokens: tuple[MatchToken, ...],
    *,
    policy: MatchPolicy,
    continuation_inputs: tuple[_ContinuationInput, ...],
    grapheme_usage: _GraphemeSearchUsage,
) -> tuple[MatchRelation, float]:
    """Create one bounded paired relation and its deterministic local cost."""
    source_text = "".join(token.text for token in source_tokens)
    target_text = "".join(token.text for token in target_tokens)
    comparison_view_cache = grapheme_usage.comparison_views
    source_view = _comparison_view(
        source_text, policy=policy, cache=comparison_view_cache
    )
    target_view = _comparison_view(
        target_text, policy=policy, cache=comparison_view_cache
    )
    source_scoring_text, source_continuation = _logical_text_for_tokens(
        source_tokens, source_text, continuation_inputs=continuation_inputs
    )
    target_scoring_text, target_continuation = _logical_text_for_tokens(
        target_tokens, target_text, continuation_inputs=continuation_inputs
    )
    source_scoring_view = _comparison_view(
        source_scoring_text, policy=policy, cache=comparison_view_cache
    )
    target_scoring_view = _comparison_view(
        target_scoring_text, policy=policy, cache=comparison_view_cache
    )
    relation_kind = _paired_kind(source_tokens, target_tokens)
    operations, _physical_cost = _grapheme_alignment_operations(
        source_view,
        target_view,
        policy=policy,
        grapheme_usage=grapheme_usage,
    )
    _scoring_operations, cost = _grapheme_alignment_operations(
        source_scoring_view,
        target_scoring_view,
        policy=policy,
        grapheme_usage=grapheme_usage,
    )
    continuation_warnings = tuple(
        f"PGDP logical candidate {continuation.continuation_id} ({continuation.decision})"
        for continuation in (source_continuation, target_continuation)
        if continuation is not None
    )
    return (
        MatchRelation(
            kind=relation_kind,
            source_token_ids=tuple(token.token_id for token in source_tokens),
            target_token_ids=tuple(token.token_id for token in target_tokens),
            operations=operations,
            source_comparison=source_view,
            target_comparison=target_view,
            continuation_references=_relation_continuation_references(
                source_tokens,
                target_tokens,
                continuation_inputs=continuation_inputs,
            ),
            warnings=(
                f"comparison normalization {policy.comparison_normalization}",
                *continuation_warnings,
            ),
        ),
        cost,
    )


def _paired_kind(
    source_tokens: tuple[MatchToken, ...], target_tokens: tuple[MatchToken, ...]
) -> MatchRelationKind:
    """Return the only valid relation kind for a bounded paired transition."""
    if len(source_tokens) == 1 and len(target_tokens) == 1:
        return MatchRelationKind.ONE_TO_ONE
    if len(source_tokens) == 1:
        return MatchRelationKind.SOURCE_TO_FRAGMENTS
    return MatchRelationKind.SOURCES_TO_ONE


def _source_only_relation(token: MatchToken) -> MatchRelation:
    """Return one physical source-only relation without changing its token."""
    grapheme_count = len(split_graphemes(token.text))
    return MatchRelation(
        kind=MatchRelationKind.SOURCE_ONLY,
        source_token_ids=(token.token_id,),
        target_token_ids=(),
        operations=(
            MatchOperation(
                kind=MatchOperationKind.SOURCE_ONLY_DELETION,
                source_grapheme_range=(0, grapheme_count),
                target_grapheme_range=(0, 0),
            ),
        ),
    )


def _target_only_relation(token: MatchToken) -> MatchRelation:
    """Return one physical target-only relation without changing its token."""
    grapheme_count = len(split_graphemes(token.text))
    return MatchRelation(
        kind=MatchRelationKind.TARGET_ONLY,
        source_token_ids=(),
        target_token_ids=(token.token_id,),
        operations=(
            MatchOperation(
                kind=MatchOperationKind.TARGET_ONLY_INSERTION,
                source_grapheme_range=(0, 0),
                target_grapheme_range=(0, grapheme_count),
            ),
        ),
    )


def _extend_path(path: _Path, relation: MatchRelation, cost: float) -> _Path:
    """Append one transition relation to a retained DP path."""
    return _Path(
        total_cost=path.total_cost + cost,
        relations=(*path.relations, relation),
        relation_ids=(*path.relation_ids, relation.relation_id or ""),
    )


def _retain_path(
    paths: list[_Path],
    candidate: _Path,
    *,
    relation_key_cache: dict[str, _RelationTieBreakKey],
) -> None:
    """Keep the two distinct paths with the policy's deterministic ordering."""
    if not paths:
        paths.append(candidate)
        return
    if len(paths) == 2 and candidate.total_cost > paths[1].total_cost:
        return
    if any(
        path.total_cost == candidate.total_cost
        and path.relation_ids == candidate.relation_ids
        for path in paths
    ):
        return
    if _path_is_better(candidate, paths[0], relation_key_cache):
        paths.insert(0, candidate)
        del paths[2:]
        return
    if len(paths) == 1 or _path_is_better(candidate, paths[1], relation_key_cache):
        paths.insert(1, candidate)
        del paths[2:]


def _exhaustion_reasons(
    *,
    state_exhausted: bool,
    transition_exhausted: bool,
    grapheme_state_exhausted: bool,
) -> tuple[MatchQuarantineReason, ...]:
    """Return explicit reasons why bounded search cannot be accepted."""
    reasons: list[MatchQuarantineReason] = []
    if state_exhausted:
        reasons.append(MatchQuarantineReason.STATE_LIMIT_EXHAUSTED)
    if transition_exhausted:
        reasons.append(MatchQuarantineReason.TRANSITION_LIMIT_EXHAUSTED)
    if grapheme_state_exhausted:
        reasons.append(MatchQuarantineReason.GRAPHEME_STATE_LIMIT_EXHAUSTED)
    return tuple(reasons)


def _quarantined_fallback(
    source_document: MatchDocument,
    target_document: MatchDocument,
    *,
    policy: MatchPolicy,
    source_tokens: tuple[MatchToken, ...],
    target_tokens: tuple[MatchToken, ...],
    reasons: tuple[MatchQuarantineReason, ...],
    state_count: int,
    transition_count: int,
    search_evidence: MatchSearchEvidence,
    continuation_reasons: tuple[MatchQuarantineReason, ...],
    continuation_warnings: tuple[str, ...],
    continuation_inputs: tuple[_ContinuationInput, ...],
) -> MatchGraph:
    """Return a complete review-only path when the bounded search is exhausted."""
    relations = tuple(_source_only_relation(token) for token in source_tokens) + tuple(
        _target_only_relation(token) for token in target_tokens
    )
    total_cost = (
        sum(len(split_graphemes(token.text)) for token in source_tokens)
        * policy.source_only_cost
        + sum(len(split_graphemes(token.text)) for token in target_tokens)
        * policy.target_only_cost
    )
    return MatchGraph(
        source_document=source_document,
        target_document=target_document,
        policy=policy,
        best_alternative=MatchAlternative(
            total_cost=total_cost,
            relations=relations,
            warnings=("bounded search fallback",),
        ),
        runner_up_alternative=None,
        runner_up_margin=None,
        accepted=False,
        quarantine_reasons=_unique_reasons(
            (
                *reasons,
                *continuation_reasons,
                *(
                    (MatchQuarantineReason.INCOMPATIBLE_CONTINUATION,)
                    if continuation_inputs
                    else ()
                ),
            )
        ),
        search_evidence=search_evidence,
        warnings=(
            f"bounded matcher stopped after {state_count} states and {transition_count} transitions",
            *continuation_warnings,
        ),
    )


def _graph_from_paths(
    source_document: MatchDocument,
    target_document: MatchDocument,
    *,
    policy: MatchPolicy,
    best: _Path,
    runner_up: _Path | None,
    quarantine_reasons: tuple[MatchQuarantineReason, ...],
    continuation_inputs: tuple[_ContinuationInput, ...],
    search_evidence: MatchSearchEvidence,
    warnings: tuple[str, ...],
) -> MatchGraph:
    """Build a canonical graph and quarantine close alternatives before review."""
    best_alternative = MatchAlternative(
        total_cost=best.total_cost,
        relations=best.relations,
    )
    runner_up_alternative = (
        None
        if runner_up is None
        else MatchAlternative(
            total_cost=runner_up.total_cost,
            relations=runner_up.relations,
        )
    )
    margin = None if runner_up is None else runner_up.total_cost - best.total_cost
    reasons = _unique_reasons(
        (
            *quarantine_reasons,
            *_missing_continuation_reasons(
                best,
                runner_up,
                continuation_inputs=continuation_inputs,
            ),
            *_ambiguity_reasons(margin, policy=policy),
        )
    )
    return MatchGraph(
        source_document=source_document,
        target_document=target_document,
        policy=policy,
        best_alternative=best_alternative,
        runner_up_alternative=runner_up_alternative,
        runner_up_margin=margin,
        accepted=not reasons,
        quarantine_reasons=reasons,
        search_evidence=search_evidence,
        warnings=warnings,
    )


def _ambiguity_reasons(
    margin: float | None, *, policy: MatchPolicy
) -> tuple[MatchQuarantineReason, ...]:
    """Return review reasons for equal or insufficiently separated paths."""
    if margin is None:
        return ()
    reasons: list[MatchQuarantineReason] = []
    if margin == 0:
        reasons.append(MatchQuarantineReason.TIE)
    if margin < policy.low_margin_threshold:
        reasons.append(MatchQuarantineReason.LOW_MARGIN)
    return tuple(reasons)


def _comparison_view(
    text: str,
    *,
    policy: MatchPolicy,
    cache: dict[str, ComparisonView],
) -> ComparisonView:
    """Build or reuse the policy-selected source-preserving comparison view."""
    cached = cache.get(text)
    if cached is not None:
        return cached
    if (
        policy.comparison_normalization
        is MatchComparisonNormalization.UNICODE_CASEFOLD_V1
    ):
        view = build_comparison_view(text, casefold_all=True)
        cache[text] = view
        return view
    msg = f"unsupported comparison normalization {policy.comparison_normalization}"
    raise ValueError(msg)


def _validate_tie_break_rule(policy: MatchPolicy) -> None:
    """Verify the policy selects a supported deterministic tie-break rule."""
    if policy.tie_break_rule is not MatchTieBreakRule.CANONICAL_RELATION_PATH_BYTES_V1:
        msg = f"unsupported tie-break rule {policy.tie_break_rule}"
        raise ValueError(msg)


def _json_str_bytes(value: str) -> bytes:
    """Return canonical UTF-8 JSON string bytes matching json.dumps(ensure_ascii=False)."""
    return encode_basestring(value).encode("utf-8")


def _json_str_seq_key(values: tuple[str, ...]) -> tuple[bytes, ...]:
    """Return an order-preserving tuple key for a JSON array of strings."""
    return (*(_json_str_bytes(value) for value in values), b"]")


def _artifact_range_key(artifact_range: ArtifactRange) -> _ArtifactRangeKey:
    """Return an order-preserving tuple key for a serialized ArtifactRange."""
    return (
        _json_str_bytes(artifact_range.artifact_id),
        artifact_range.artifact_sha256,
        f"{artifact_range.byte_end},",
        f"{artifact_range.byte_start},",
        f"{artifact_range.grapheme_end},",
        f"{artifact_range.grapheme_start}}}",
    )


def _artifact_range_seq_key(
    ranges: tuple[ArtifactRange, ...],
) -> tuple[_ArtifactRangeKey, ...]:
    """Return an order-preserving tuple key for a JSON array of ArtifactRange objects."""
    return (*(_artifact_range_key(item) for item in ranges), _ARTIFACT_RANGE_END)


def _continuation_ref_key(
    reference: MatchContinuationReference,
) -> _ContinuationRefKey:
    """Return an order-preserving tuple key for a serialized continuation reference."""
    return (
        _json_str_bytes(reference.continuation_id),
        _json_str_bytes(reference.decision),
        _json_str_bytes(reference.evidence_artifact_id),
        _json_str_bytes(reference.evidence_artifact_path),
        reference.evidence_sha256,
        _artifact_range_seq_key(reference.left_fragment_grapheme_ranges),
        _json_str_bytes(reference.left_fragment_text),
        _json_str_bytes(reference.left_fragment_token_id),
        _json_str_seq_key(reference.relation_source_token_ids),
        _json_str_seq_key(reference.relation_target_token_ids),
        _artifact_range_seq_key(reference.right_fragment_grapheme_ranges),
        _json_str_bytes(reference.right_fragment_text),
        _json_str_bytes(reference.right_fragment_token_id),
    )


def _relation_tie_break_key(
    relation: MatchRelation,
    cache: dict[str, _RelationTieBreakKey],
) -> _RelationTieBreakKey:
    """Return a cached tuple key order-isomorphic to relation.to_json_bytes()."""
    relation_id = relation.relation_id or ""
    cached = cache.get(relation_id)
    if cached is not None:
        return cached
    continuation_key: tuple[_ContinuationRefKey, ...] = (
        ()
        if not relation.continuation_references
        else (
            *(
                _continuation_ref_key(reference)
                for reference in relation.continuation_references
            ),
            _CONTINUATION_REF_END,
        )
    )
    operations_key: tuple[_MatchOpKey, ...] = (
        ()
        if not relation.operations
        else (
            *(
                (
                    operation.kind.value,
                    f"{operation.source_grapheme_range[0]},{operation.source_grapheme_range[1]}]",
                    f"{operation.target_grapheme_range[0]},{operation.target_grapheme_range[1]}]",
                )
                for operation in relation.operations
            ),
            _MATCH_OP_END,
        )
    )
    key: _RelationTieBreakKey = (
        continuation_key,
        relation.kind.value,
        operations_key,
        relation_id,
    )
    cache[relation_id] = key
    return key


def _path_tie_break_is_less(
    left: _Path,
    right: _Path,
    relation_key_cache: dict[str, _RelationTieBreakKey],
) -> bool:
    """Return whether left precedes right under canonical_relation_path_bytes."""
    left_relations = left.relations
    right_relations = right.relations
    left_ids = left.relation_ids
    right_ids = right.relation_ids
    shared = min(len(left_relations), len(right_relations))
    for index in range(shared):
        if left_ids[index] == right_ids[index]:
            continue
        return _relation_tie_break_key(
            left_relations[index], relation_key_cache
        ) < _relation_tie_break_key(right_relations[index], relation_key_cache)
    if len(left_relations) == len(right_relations):
        return False
    if not left_relations:
        return True
    if not right_relations:
        return False
    return len(left_relations) > len(right_relations)


def _path_is_better(
    candidate: _Path,
    existing: _Path,
    relation_key_cache: dict[str, _RelationTieBreakKey],
) -> bool:
    """Return whether candidate strictly precedes existing under policy ordering."""
    if candidate.total_cost != existing.total_cost:
        return candidate.total_cost < existing.total_cost
    return _path_tie_break_is_less(candidate, existing, relation_key_cache)


def _continuation_inputs(
    continuations: tuple[PgdpContinuation, ...],
) -> tuple[
    tuple[_ContinuationInput, ...],
    tuple[MatchQuarantineReason, ...],
    tuple[str, ...],
]:
    """Adapt resolved PGDP data while leaving graph contracts source-neutral."""
    inputs: list[_ContinuationInput] = []
    reasons: list[MatchQuarantineReason] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()
    for continuation in continuations:
        continuation_id = continuation.continuation_id
        if continuation_id is None:
            msg = "validated PGDP continuation must have a continuation_id"
            raise ValueError(msg)
        if continuation_id in seen_ids:
            reasons.append(MatchQuarantineReason.INCOMPATIBLE_CONTINUATION)
            warnings.append(f"duplicate PGDP continuation {continuation_id}")
            continue
        seen_ids.add(continuation_id)
        if (
            continuation.decision is PgdpContinuationDecision.AMBIGUOUS
            or continuation.quarantine_reasons
        ):
            reasons.append(MatchQuarantineReason.UNRESOLVED_CONTINUATION)
            warnings.append(f"unresolved PGDP continuation {continuation_id}")
            continue
        inputs.append(
            _ContinuationInput(
                continuation_id=continuation_id,
                evidence_artifact_id="pgdp-continuations",
                evidence_artifact_path=f"continuations/{continuation_id}.json",
                evidence_sha256=hashlib.sha256(
                    continuation.to_json_bytes()
                ).hexdigest(),
                decision=continuation.decision.value,
                logical_text=continuation.logical_candidates[0].text,
                left_fragment_token_id=continuation.left_fragment.token_id,
                right_fragment_token_id=continuation.right_fragment.token_id,
                left_fragment_text=continuation.left_fragment.text,
                right_fragment_text=continuation.right_fragment.text,
                left_fragment_grapheme_ranges=(
                    continuation.left_fragment.grapheme_ranges
                ),
                right_fragment_grapheme_ranges=(
                    continuation.right_fragment.grapheme_ranges
                ),
            )
        )
    return tuple(inputs), _unique_reasons(tuple(reasons)), tuple(warnings)


def _surface_document_for_continuations(
    document: MatchDocument,
    continuations: tuple[PgdpContinuation, ...],
) -> tuple[
    MatchDocument,
    tuple[MatchQuarantineReason, ...],
    tuple[str, ...],
]:
    """Build an adapter surface only for resolved evidence present in one document."""
    document_tokens = _ordered_tokens(document)
    document_token_ids = frozenset(token.token_id for token in document_tokens)
    document_range_keys = frozenset(
        source_range.to_json_bytes()
        for token in document_tokens
        for source_range in token.artifact_ranges
    )
    surface = document
    reasons: list[MatchQuarantineReason] = []
    warnings: list[str] = []
    for continuation in continuations:
        if (
            continuation.decision is PgdpContinuationDecision.AMBIGUOUS
            or continuation.quarantine_reasons
            or not _continuation_has_document_round(
                continuation, document_token_ids, document_range_keys
            )
        ):
            continue
        try:
            surface = build_pgdp_surface_document(surface, (continuation,))
        except ValueError as error:
            reasons.append(MatchQuarantineReason.INCOMPATIBLE_CONTINUATION)
            warnings.append(
                f"could not build PGDP matching surface for {continuation.continuation_id}: {error}"
            )
    return surface, _unique_reasons(tuple(reasons)), tuple(warnings)


def _continuation_has_document_round(
    continuation: PgdpContinuation,
    document_token_ids: frozenset[str],
    document_range_keys: frozenset[bytes],
) -> bool:
    """Return whether a continuation has one complete evidence round in a document."""
    return any(
        {
            evidence.left_fragment.token_id,
            evidence.right_fragment.token_id,
        }.issubset(document_token_ids)
        and {
            marker_range.to_json_bytes()
            for marker_range in evidence.marker_evidence.marker_ranges
        }.issubset(document_range_keys)
        for evidence in continuation.round_evidence
    )


def _logical_text_for_tokens(
    tokens: tuple[MatchToken, ...],
    physical_text: str,
    *,
    continuation_inputs: tuple[_ContinuationInput, ...],
) -> tuple[str, _ContinuationInput | None]:
    """Select a resolved continuation candidate without changing physical tokens."""
    token_ids = frozenset(token.token_id for token in tokens)
    matching = tuple(
        continuation
        for continuation in continuation_inputs
        if {
            continuation.left_fragment_token_id,
            continuation.right_fragment_token_id,
        }.issubset(token_ids)
        and physical_text
        == continuation.left_fragment_text + continuation.right_fragment_text
    )
    if not matching:
        return physical_text, None
    selected = min(matching, key=lambda continuation: continuation.continuation_id)
    return selected.logical_text, selected


def _relation_continuation_references(
    source_tokens: tuple[MatchToken, ...],
    target_tokens: tuple[MatchToken, ...],
    *,
    continuation_inputs: tuple[_ContinuationInput, ...],
) -> tuple[MatchContinuationReference, ...]:
    """Attach PGDP provenance when both physical fragments share one relation side."""
    source_ids = tuple(token.token_id for token in source_tokens)
    target_ids = tuple(token.token_id for token in target_tokens)
    source_id_set = frozenset(source_ids)
    target_id_set = frozenset(target_ids)
    source_tokens_by_id = {token.token_id: token for token in source_tokens}
    target_tokens_by_id = {token.token_id: token for token in target_tokens}
    references: list[MatchContinuationReference] = []
    for continuation in continuation_inputs:
        fragment_ids = frozenset(
            (
                continuation.left_fragment_token_id,
                continuation.right_fragment_token_id,
            )
        )
        reference = MatchContinuationReference(
            continuation_id=continuation.continuation_id,
            evidence_artifact_id=continuation.evidence_artifact_id,
            evidence_artifact_path=continuation.evidence_artifact_path,
            evidence_sha256=continuation.evidence_sha256,
            decision=continuation.decision,
            left_fragment_token_id=continuation.left_fragment_token_id,
            right_fragment_token_id=continuation.right_fragment_token_id,
            left_fragment_text=continuation.left_fragment_text,
            right_fragment_text=continuation.right_fragment_text,
            left_fragment_grapheme_ranges=continuation.left_fragment_grapheme_ranges,
            right_fragment_grapheme_ranges=continuation.right_fragment_grapheme_ranges,
            relation_source_token_ids=source_ids,
            relation_target_token_ids=target_ids,
        )
        source_matches = fragment_ids.issubset(source_id_set) and (
            continuation_reference_matches_document_side(reference, source_tokens_by_id)
        )
        target_matches = fragment_ids.issubset(target_id_set) and (
            continuation_reference_matches_document_side(reference, target_tokens_by_id)
        )
        if source_matches or target_matches:
            references.append(reference)
    return tuple(references)


def _retain_partial_path(
    best_partials: list[tuple[tuple[int, int], _Path]],
    state: tuple[int, int],
    path: _Path,
    relation_key_cache: dict[str, _RelationTieBreakKey],
) -> None:
    """Keep the two smallest partial DP paths under canonical policy ordering."""
    if len(best_partials) == 2 and path.total_cost > best_partials[1][1].total_cost:
        return
    if not best_partials:
        best_partials.append((state, path))
        return
    if _path_is_better(path, best_partials[0][1], relation_key_cache):
        best_partials.insert(0, (state, path))
        del best_partials[2:]
        return
    if len(best_partials) == 1 or _path_is_better(
        path, best_partials[1][1], relation_key_cache
    ):
        best_partials.insert(1, (state, path))
        del best_partials[2:]


def _search_evidence(
    cells: dict[tuple[int, int], list[_Path]],
    *,
    source_token_count: int,
    target_token_count: int,
    state_count: int,
    state_iteration_count: int,
    transition_count: int,
    grapheme_state_count: int,
    grapheme_work_count: int,
    policy: MatchPolicy,
    relation_key_cache: dict[str, _RelationTieBreakKey],
) -> MatchSearchEvidence:
    """Preserve the best complete and partial dynamic-program paths."""
    complete = tuple(cells.get((source_token_count, target_token_count), ()))
    best_partials: list[tuple[tuple[int, int], _Path]] = []
    for state, paths in cells.items():
        if state == (source_token_count, target_token_count):
            continue
        for path in paths:
            _retain_partial_path(best_partials, state, path, relation_key_cache)
    partial_paths = tuple(
        _search_path_evidence(path, state=state) for state, path in best_partials
    )
    return MatchSearchEvidence(
        source_token_count=source_token_count,
        target_token_count=target_token_count,
        state_count=state_count,
        state_iteration_count=state_iteration_count,
        transition_count=transition_count,
        grapheme_state_count=grapheme_state_count,
        grapheme_work_count=grapheme_work_count,
        max_state_count=policy.max_state_count,
        max_transition_count=policy.max_transition_count,
        max_grapheme_state_count=policy.max_grapheme_state_count,
        max_grapheme_work_count=policy.max_grapheme_work_count,
        best_complete_path=(
            None
            if not complete
            else _search_path_evidence(
                complete[0], state=(source_token_count, target_token_count)
            )
        ),
        runner_up_complete_path=(
            None
            if len(complete) < 2
            else _search_path_evidence(
                complete[1], state=(source_token_count, target_token_count)
            )
        ),
        partial_paths=partial_paths,
    )


def _search_path_evidence(
    path: _Path, *, state: tuple[int, int]
) -> MatchSearchPathEvidence:
    """Snapshot one internal path as immutable public search evidence."""
    return MatchSearchPathEvidence(
        source_tokens_consumed=state[0],
        target_tokens_consumed=state[1],
        total_cost=path.total_cost,
        relations=path.relations,
    )


def _missing_continuation_reasons(
    best: _Path,
    runner_up: _Path | None,
    *,
    continuation_inputs: tuple[_ContinuationInput, ...],
) -> tuple[MatchQuarantineReason, ...]:
    """Quarantine resolved PGDP evidence that no returned relation can carry."""
    projected_ids = {
        reference.continuation_id
        for path in (best, runner_up)
        if path is not None
        for relation in path.relations
        for reference in relation.continuation_references
    }
    if all(
        continuation.continuation_id in projected_ids
        for continuation in continuation_inputs
    ):
        return ()
    return (MatchQuarantineReason.INCOMPATIBLE_CONTINUATION,)


def _unique_reasons(
    reasons: tuple[MatchQuarantineReason, ...],
) -> tuple[MatchQuarantineReason, ...]:
    """Preserve first occurrence while returning canonical immutable reasons."""
    return tuple(dict.fromkeys(reasons))


def _grapheme_alignment_operations(
    source_view: ComparisonView,
    target_view: ComparisonView,
    *,
    policy: MatchPolicy,
    grapheme_usage: _GraphemeSearchUsage,
) -> tuple[tuple[MatchOperation, ...], float]:
    """Derive deterministic raw edit partitions from typography comparison views."""
    source_count = len(source_view.graphemes)
    target_count = len(target_view.graphemes)
    state_need = (source_count + 1) * (target_count + 1)
    work_need = state_need * (1 + 3 * (source_count + target_count + 1))
    grapheme_usage.largest_state_need = max(
        grapheme_usage.largest_state_need, state_need
    )
    grapheme_usage.required_work_count += work_need
    if (
        state_need > policy.max_grapheme_state_count
        or grapheme_usage.required_work_count > policy.max_grapheme_work_count
    ):
        raise _GraphemeStateLimitExceededError
    cells: list[list[tuple[float, tuple[MatchOperation, ...]] | None]] = [
        [None] * (target_count + 1) for _ in range(source_count + 1)
    ]
    cells[0][0] = (0.0, ())
    for source_index in range(source_count + 1):
        for target_index in range(target_count + 1):
            current = cells[source_index][target_index]
            if current is None:
                continue
            cost, operations = current
            if source_index < source_count and target_index < target_count:
                kind = (
                    MatchOperationKind.MATCH
                    if source_view.graphemes[source_index]
                    == target_view.graphemes[target_index]
                    else MatchOperationKind.SUBSTITUTION
                )
                _retain_local_alignment(
                    cells,
                    source_index + 1,
                    target_index + 1,
                    cost
                    + (
                        policy.exact_match_cost
                        if kind is MatchOperationKind.MATCH
                        else policy.substitution_cost
                    ),
                    (
                        *operations,
                        MatchOperation(
                            kind=kind,
                            source_grapheme_range=(source_index, source_index + 1),
                            target_grapheme_range=(target_index, target_index + 1),
                        ),
                    ),
                )
            if source_index < source_count:
                _retain_local_alignment(
                    cells,
                    source_index + 1,
                    target_index,
                    cost + policy.source_only_cost,
                    (
                        *operations,
                        MatchOperation(
                            kind=MatchOperationKind.SOURCE_ONLY_DELETION,
                            source_grapheme_range=(source_index, source_index + 1),
                            target_grapheme_range=(target_index, target_index),
                        ),
                    ),
                )
            if target_index < target_count:
                _retain_local_alignment(
                    cells,
                    source_index,
                    target_index + 1,
                    cost + policy.target_only_cost,
                    (
                        *operations,
                        MatchOperation(
                            kind=MatchOperationKind.TARGET_ONLY_INSERTION,
                            source_grapheme_range=(source_index, source_index),
                            target_grapheme_range=(target_index, target_index + 1),
                        ),
                    ),
                )
    result = cells[source_count][target_count]
    if result is None:
        msg = "grapheme alignment could not produce an operation path"
        raise RuntimeError(msg)
    return (
        _project_comparison_operations(
            result[1], source_view=source_view, target_view=target_view
        ),
        result[0],
    )


def _project_comparison_operations(
    operations: tuple[MatchOperation, ...],
    *,
    source_view: ComparisonView,
    target_view: ComparisonView,
) -> tuple[MatchOperation, ...]:
    """Project normalized edit steps to complete, non-overlapping raw ranges."""
    projected: list[tuple[MatchOperation, tuple[int, int], tuple[int, int]]] = []
    for operation in operations:
        source_range = _raw_range_for_comparison_range(
            source_view, operation.source_grapheme_range
        )
        target_range = _raw_range_for_comparison_range(
            target_view, operation.target_grapheme_range
        )
        if projected and (
            source_range[0] < projected[-1][1][1]
            or target_range[0] < projected[-1][2][1]
        ):
            previous, previous_source, previous_target = projected.pop()
            projected.append(
                (
                    MatchOperation(
                        kind=(
                            MatchOperationKind.TARGET_ONLY_INSERTION
                            if previous.source_grapheme_range[0]
                            == operation.source_grapheme_range[1]
                            else MatchOperationKind.SOURCE_ONLY_DELETION
                            if previous.target_grapheme_range[0]
                            == operation.target_grapheme_range[1]
                            else MatchOperationKind.SUBSTITUTION
                        ),
                        source_grapheme_range=(
                            previous.source_grapheme_range[0],
                            operation.source_grapheme_range[1],
                        ),
                        target_grapheme_range=(
                            previous.target_grapheme_range[0],
                            operation.target_grapheme_range[1],
                        ),
                    ),
                    (previous_source[0], max(previous_source[1], source_range[1])),
                    (previous_target[0], max(previous_target[1], target_range[1])),
                )
            )
            continue
        projected.append((operation, source_range, target_range))

    raw_operations: list[MatchOperation] = []
    source_cursor = 0
    target_cursor = 0
    for comparison_operation, source_range, target_range in projected:
        source_start, source_end = source_range
        target_start, target_end = target_range
        if source_cursor < source_start:
            raw_operations.append(
                MatchOperation(
                    kind=MatchOperationKind.SOURCE_ONLY_DELETION,
                    source_grapheme_range=(source_cursor, source_start),
                    target_grapheme_range=(target_cursor, target_cursor),
                )
            )
        if target_cursor < target_start:
            raw_operations.append(
                MatchOperation(
                    kind=MatchOperationKind.TARGET_ONLY_INSERTION,
                    source_grapheme_range=(source_start, source_start),
                    target_grapheme_range=(target_cursor, target_start),
                )
            )
        raw_operations.append(
            MatchOperation(
                kind=_projected_operation_kind(
                    comparison_operation,
                    source_range=source_range,
                    target_range=target_range,
                    source_view=source_view,
                    target_view=target_view,
                ),
                source_grapheme_range=source_range,
                target_grapheme_range=target_range,
            )
        )
        source_cursor = source_end
        target_cursor = target_end
    source_count = len(split_graphemes(source_view.source_text))
    target_count = len(split_graphemes(target_view.source_text))
    if source_cursor < source_count:
        raw_operations.append(
            MatchOperation(
                kind=MatchOperationKind.SOURCE_ONLY_DELETION,
                source_grapheme_range=(source_cursor, source_count),
                target_grapheme_range=(target_cursor, target_cursor),
            )
        )
    if target_cursor < target_count:
        raw_operations.append(
            MatchOperation(
                kind=MatchOperationKind.TARGET_ONLY_INSERTION,
                source_grapheme_range=(source_count, source_count),
                target_grapheme_range=(target_cursor, target_count),
            )
        )
    return tuple(raw_operations)


def _raw_range_for_comparison_range(
    view: ComparisonView, comparison_range: tuple[int, int]
) -> tuple[int, int]:
    """Map a comparison range to a raw grapheme range or its raw boundary."""
    start, end = comparison_range
    if start == end:
        if start == 0:
            return 0, 0
        previous = view.source_grapheme_map[start - 1]
        boundary = max(previous) + 1
        return boundary, boundary
    mapped = tuple(
        source_index
        for indices in view.source_grapheme_map[start:end]
        for source_index in indices
    )
    if not mapped:
        boundary = _raw_range_for_comparison_range(view, (start, start))[0]
        return boundary, boundary
    return min(mapped), max(mapped) + 1


def _projected_operation_kind(
    comparison_operation: MatchOperation,
    *,
    source_range: tuple[int, int],
    target_range: tuple[int, int],
    source_view: ComparisonView,
    target_view: ComparisonView,
) -> MatchOperationKind:
    """Choose a raw edit kind after normalized coordinates have been projected."""
    source_consumed = source_range[0] < source_range[1]
    target_consumed = target_range[0] < target_range[1]
    if not source_consumed:
        return MatchOperationKind.TARGET_ONLY_INSERTION
    if not target_consumed:
        return MatchOperationKind.SOURCE_ONLY_DELETION
    source_start, source_end = comparison_operation.source_grapheme_range
    target_start, target_end = comparison_operation.target_grapheme_range
    if (
        source_view.graphemes[source_start:source_end]
        == target_view.graphemes[target_start:target_end]
    ):
        return MatchOperationKind.MATCH
    return MatchOperationKind.SUBSTITUTION


def _retain_local_alignment(
    cells: list[list[tuple[float, tuple[MatchOperation, ...]] | None]],
    source_index: int,
    target_index: int,
    cost: float,
    operations: tuple[MatchOperation, ...],
) -> None:
    """Keep a deterministic cost-then-edit-kind candidate for a local state."""
    current = cells[source_index][target_index]
    candidate_key = (cost, tuple(operation.kind.value for operation in operations))
    if current is None:
        cells[source_index][target_index] = (cost, operations)
        return
    current_key = (current[0], tuple(operation.kind.value for operation in current[1]))
    if candidate_key < current_key:
        cells[source_index][target_index] = (cost, operations)
