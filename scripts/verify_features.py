"""Run deterministic ``sh verify feat.<id>`` blocks from ``docs/features/*.md``."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

_DECL_RE = re.compile(r"`(feat\.[a-z0-9][a-z0-9._-]*)`")
_FENCE_RE = re.compile(
    r"^```(?:sh|bash|text)\s+(verify|manual|judgment)\s+(feat\.[a-z0-9][a-z0-9._-]*)(?:\s+(.*))?$"
)


@dataclass(frozen=True)
class FeatureBlock:
    """One fenced verification/manual/judgment block in a feature doc."""

    feature_id: str
    kind: str
    reason: str
    source: Path
    body: str


def _parse_doc(path: Path) -> tuple[set[str], list[FeatureBlock]]:
    declared: set[str] = set()
    blocks: list[FeatureBlock] = []
    lines = path.read_text(encoding="utf-8").splitlines()
    in_subfeatures = False
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if line.startswith("## "):
            in_subfeatures = line.strip() == "## Sub-features"
        elif in_subfeatures:
            for match in _DECL_RE.finditer(line):
                declared.add(match.group(1))
        fence = _FENCE_RE.match(line.strip())
        if fence:
            kind, fid, reason = (
                fence.group(1),
                fence.group(2),
                (fence.group(3) or "").strip(),
            )
            body_lines: list[str] = []
            idx += 1
            while idx < len(lines) and lines[idx].strip() != "```":
                body_lines.append(lines[idx])
                idx += 1
            blocks.append(
                FeatureBlock(fid, kind, reason, path, "\n".join(body_lines) + "\n")
            )
        idx += 1
    return declared, blocks


def _run_block(block: FeatureBlock, repo_root: Path, evidence_dir: Path) -> bool:
    bash = shutil.which("bash")
    if bash is None:
        sys.stderr.write("bash is not on PATH\n")
        return False
    scratch_dir = Path(tempfile.mkdtemp(prefix=f"scratch-{block.feature_id}-"))
    env = dict(os.environ)
    env["REPO_ROOT"] = str(repo_root)
    env["SCRATCH_DIR"] = str(scratch_dir)
    env["EVIDENCE_DIR"] = str(evidence_dir)
    env["TMPDIR"] = str(scratch_dir)
    try:
        completed = subprocess.run(  # noqa: S603
            [bash, "-euo", "pipefail", "-c", block.body],
            cwd=repo_root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        shutil.rmtree(scratch_dir, ignore_errors=True)
    log_path = evidence_dir / f"{block.feature_id}.log"
    log_path.write_text(
        f"exit={completed.returncode}\n--- stdout ---\n{completed.stdout}\n--- stderr ---\n{completed.stderr}\n",
        encoding="utf-8",
    )
    if completed.returncode != 0:
        sys.stderr.write(
            f"FAIL {block.feature_id} (exit {completed.returncode}): see {log_path}\n"
        )
        return False
    sys.stdout.write(f"PASS {block.feature_id}\n")
    return True


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for feature verification."""
    parser = argparse.ArgumentParser(
        description="Verify docs/features/*.md proof blocks."
    )
    parser.add_argument(
        "--list", action="store_true", help="List discovered feature blocks."
    )
    parser.add_argument(
        "--strict-coverage",
        action="store_true",
        help="Fail if any declared feat.<id> lacks a verify/manual/judgment block.",
    )
    parser.add_argument(
        "--filter", default="", help="Only run blocks matching substring."
    )
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    features_dir = repo_root / "docs" / "features"
    declared: set[str] = set()
    blocks: list[FeatureBlock] = []
    for doc in sorted(features_dir.glob("*.md")):
        if doc.name == "README.md":
            continue
        doc_decl, doc_blocks = _parse_doc(doc)
        declared.update(doc_decl)
        blocks.extend(doc_blocks)

    covered = {b.feature_id for b in blocks}
    missing = sorted(declared - covered)
    if args.strict_coverage and missing:
        sys.stderr.write(f"Uncovered sub-features: {', '.join(missing)}\n")
        return 1

    if args.list:
        for block in blocks:
            sys.stdout.write(f"{block.kind}\t{block.feature_id}\t{block.source.name}\n")
        return 0

    evidence_dir = Path(f"/tmp/verify-pdomain-book-contracts-{int(time.time())}")  # noqa: S108
    evidence_dir.mkdir(parents=True, exist_ok=True)
    failed = 0
    for block in blocks:
        if args.filter and args.filter not in block.feature_id:
            continue
        if block.kind != "verify":
            sys.stdout.write(
                f"UNRUN ({block.kind}: {block.reason}) {block.feature_id}\n"
            )
            continue
        if not _run_block(block, repo_root, evidence_dir):
            failed += 1
    sys.stdout.write(f"Evidence directory: {evidence_dir}\n")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
