"""Project parsed code to index metadata and resolve its pinned source."""

from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from typing import Any

from .r_parser import parse_r_file
from .source import SourceSpan, SourceText, source_bytes


def _raw_root(kb_dir: Path) -> Path:
    root = kb_dir.resolve(strict=True)
    raw = (root / "raw").resolve(strict=True)
    if not raw.is_relative_to(root):
        raise ValueError("Raw source directory escapes its knowledge base")
    return raw


def _snapshot_path(kb_dir: Path, digest: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Invalid code source digest")
    root = kb_dir.resolve(strict=True)
    path = root / "code_sources" / f"{digest}.R"
    if not path.resolve().is_relative_to(root):
        raise ValueError("Code snapshot path escapes its knowledge base")
    return path


def _publish_snapshot(path: Path, raw: bytes) -> None:
    if path.is_file() and sha256(path.read_bytes()).hexdigest() == path.stem:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(raw)
            handle.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def load_code_units(
    kb_dir: Path, file_path: Path, rscript: str
) -> list[tuple[str, dict[str, Any]]]:
    raw_root = _raw_root(kb_dir)
    path = file_path.resolve(strict=True)
    relative = path.relative_to(raw_root).as_posix()
    result = parse_r_file(raw_root, relative, rscript=rscript)
    if result.status != "ok":
        raise ValueError(f"R parsing failed ({result.status}): {result.detail}")
    if not result.units:
        return []

    raw = source_bytes(raw_root, relative)
    if sha256(raw).hexdigest() != result.file_sha256:
        raise ValueError("R source changed during indexing")
    text = SourceText(raw.decode("utf-8-sig"))
    records = []
    for unit in result.units:
        span = unit.span
        records.append((
            text.slice(span),
            {
                "file_path": str(path),
                "file_name": path.name,
                "code_unit_id": unit.unit_id,
                "code_relative_path": unit.relative_path,
                "code_source_version": unit.source_version,
                "code_file_sha256": unit.file_sha256,
                "code_kind": unit.kind,
                "code_symbol": unit.symbol or "",
                "code_parent_id": unit.parent_id or "",
                "code_start_line": span.start_line,
                "code_start_column": span.start_column,
                "code_end_line": span.end_line,
                "code_end_column": span.end_column,
                "code_facts": json.dumps([asdict(fact) for fact in unit.facts]),
            },
        ))
    _publish_snapshot(_snapshot_path(kb_dir, result.file_sha256), raw)
    return records


def read_code_evidence(kb_dir: Path, metadata: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    relative = Path(metadata["code_relative_path"])
    if relative.is_absolute() or relative.drive or ".." in relative.parts:
        raise ValueError("Invalid code source path")
    raw_root = _raw_root(kb_dir)
    candidate = (raw_root / relative).resolve(strict=True)
    if not candidate.is_relative_to(raw_root) or not candidate.is_file():
        raise ValueError("R source is no longer attached to this knowledge base")
    digest = metadata["code_file_sha256"]
    snapshot = _snapshot_path(kb_dir, digest).read_bytes()
    if sha256(snapshot).hexdigest() != digest:
        raise ValueError("R snapshot hash mismatch")
    span = SourceSpan(
        metadata["code_start_line"],
        metadata["code_start_column"],
        metadata["code_end_line"],
        metadata["code_end_column"],
    )
    return SourceText(snapshot.decode("utf-8-sig")).slice(span), {
        "code_unit_id": metadata["code_unit_id"],
        "relative_path": relative.as_posix(),
        "source_digest": digest,
        "source_version": metadata["code_source_version"],
        "symbol": metadata["code_symbol"],
        "start_line": span.start_line,
        "end_line": span.end_line,
        "code_representation": metadata.get("code_representation", "raw"),
        **{
            key: metadata[key]
            for key in ("code_semantic_model", "code_semantic_prompt", "code_semantic_cache_hit")
            if key in metadata
        },
    }
