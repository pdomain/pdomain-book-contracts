<!-- agent-practice-docs: ignore -->
# Changelog

Notable changes to `pdomain-book-contracts`. Version tags follow
[Semantic Versioning](https://semver.org/).

## Unreleased (next minor)

Typography review contract `0.26.0`.

### Added

- `CorrectionDecision.REVERT` (`revert`) returns a word to unreviewed. It undoes
  either a word's first revision, or the redo that followed an earlier revert. It
  needs `undo_of`, `revision >= 2` and no replacement. The page, image and word
  revision carry forward, and so does the text: a bundle refuses a revert that
  would keep text its target changed.
- `TypographyCorrection.undo_of` names the earlier correction of the same word
  that this one undoes. It is omitted from output when unset.

### Changed

- `REVIEW_CONTRACT_VERSION` is `0.26.0`. `LabelingBundle` and `CorrectionBundle`
  still read `0.25.0`, and keep its `bundle_id`.
- A `CorrectionBundle` marked `0.25.0` is rejected if any correction carries
  `revert` or `undo_of`.
