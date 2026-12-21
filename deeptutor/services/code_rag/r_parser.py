"""Parse R syntax with R itself, without evaluating any imported expression."""

import csv
from collections import defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
from io import StringIO
from pathlib import Path
import subprocess
from typing import Literal

from .source import CodeFact, CodeUnit, SourceSpan, SourceText, source_bytes

# The fixed program reads source as data. Keep stdin untranscoded and mark it UTF-8.
_PARSE_SCRIPT = (
    'invisible(Sys.setlocale("LC_CTYPE", "")); '
    'lines <- readLines(file("stdin"), warn=FALSE, encoding="UTF-8"); '
    'parsed <- tryCatch(parse(text=lines, keep.source=TRUE, encoding="UTF-8"), '
    'error=function(err) { '
    r'cat(strsplit(conditionMessage(err), "\n", fixed=TRUE)[[1]][1], "\n", file=stderr()); '
    'quit(save="no", status=2L) }); '
    'nodes <- getParseData(parsed, includeText=FALSE); '
    r'if (!is.null(nodes)) write.table(nodes, sep="\t", quote=FALSE, row.names=FALSE)'
)
_CONTROL_TOKENS = {"IF", "FOR", "WHILE", "REPEAT"}
_COMPARISON_TOKENS = {"GT", "GE", "LT", "LE", "EQ", "NE"}
_ASSIGN_TOKENS = {"LEFT_ASSIGN", "EQ_ASSIGN", "RIGHT_ASSIGN"}


@dataclass(frozen=True, slots=True)
class RParseResult:
    relative_path: str
    file_sha256: str
    status: Literal["ok", "parse_error", "encoding_error", "parser_error"]
    units: tuple[CodeUnit, ...] = ()
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class _Node:
    node_id: int
    parent: int
    token: str
    terminal: bool
    span: SourceSpan


@dataclass(slots=True)
class _Unit:
    node: _Node
    kind: Literal["function", "top_level", "logic_block"]
    symbol: str | None = None
    parameters: tuple[str, ...] = ()
    logic_type: str | None = None
    calls: dict[str, None] = field(default_factory=dict)
    facts: list[CodeFact] = field(default_factory=list)


def _formal_facts(siblings: list[_Node], source: SourceText) -> list[CodeFact]:
    facts = []
    for index, node in enumerate(siblings):
        if node.token != "SYMBOL_FORMALS":
            continue
        name = source.slice(node.span)
        facts.append(CodeFact("parameter", name, node.span.start_line))
        if index + 2 < len(siblings):
            operator, value = siblings[index + 1 : index + 3]
            if operator.token == "EQ_FORMALS" and not value.terminal:
                facts.append(
                    CodeFact("default", f"{name} = {source.slice(value.span)}", node.span.start_line)
                )
    return facts


def _read_nodes(output: str) -> dict[int, list[_Node]]:
    children: dict[int, list[_Node]] = defaultdict(list)
    rows = csv.DictReader(StringIO(output), delimiter="\t", quoting=csv.QUOTE_NONE)
    for row in rows:
        if row["token"] == "COMMENT":
            continue
        node = _Node(
            int(row["id"]),
            int(row["parent"]),
            row["token"],
            row["terminal"] == "TRUE",
            SourceSpan(int(row["line1"]), int(row["col1"]), int(row["line2"]), int(row["col2"])),
        )
        children[node.parent].append(node)
    for siblings in children.values():
        siblings.sort(key=lambda node: (node.span.start_line, node.span.start_column))
    return children


def _function_anchor(
    node: _Node, nodes: dict[int, _Node], children: dict[int, list[_Node]], source: SourceText
) -> tuple[_Node, str | None]:
    """Include a simple assignment in a named function's source range."""
    expression = node
    while (parent := nodes.get(expression.parent)) is not None:
        siblings = children[parent.node_id]
        if len(siblings) != 3:
            break
        left, operator, right = siblings
        if left.token == "'('" and right.token == "')'" and operator == expression:
            expression = parent
            continue
        if operator.token not in _ASSIGN_TOKENS:
            break
        value, target = (left, right) if operator.token == "RIGHT_ASSIGN" else (right, left)
        target_children = children.get(target.node_id, [])
        if value == expression and len(target_children) == 1:
            symbol = target_children[0]
            if symbol.token in {"SYMBOL", "STR_CONST"}:
                return parent, source.slice(symbol.span)
        break
    return node, None


def _classify(
    children: dict[int, list[_Node]], source: SourceText
) -> tuple[dict[int, _Unit], dict[int, str]]:
    nodes = {node.node_id: node for siblings in children.values() for node in siblings}
    units: dict[int, _Unit] = {}
    controls: dict[int, str] = {}
    for parent_id, siblings in children.items():
        if parent_id == 0:
            continue
        head = siblings[0]
        if head.token in _CONTROL_TOKENS:
            controls[parent_id] = head.token.lower()
        elif head.token in ("FUNCTION", r"'\\'"):
            function = nodes[parent_id]
            anchor, symbol = _function_anchor(function, nodes, children, source)
            parameters = tuple(
                source.slice(parameter.span)
                for parameter in siblings
                if parameter.token == "SYMBOL_FORMALS"
            )
            units[anchor.node_id] = _Unit(anchor, "function", symbol, parameters)
            units[anchor.node_id].facts.extend(_formal_facts(siblings, source))
    return units, controls


def _collect_units(
    children: dict[int, list[_Node]], source: SourceText
) -> list[tuple[_Unit, int | None]]:
    functions, controls = _classify(children, source)
    collected: list[tuple[_Unit, int | None]] = []
    work = [(node, ()) for node in reversed(children.get(0, [])) if not node.terminal]
    while work:
        node, parents = work.pop()
        unit = functions.get(node.node_id)
        if unit is None and not parents:
            unit = _Unit(node, "top_level", logic_type=controls.get(node.node_id))
        elif unit is None and node.node_id in controls and parents[-1].logic_type is None:
            unit = _Unit(node, "logic_block", logic_type=controls[node.node_id])
        if unit is not None:
            source.slice(unit.node.span)
            collected.append((unit, parents[-1].node.node_id if parents else None))
            parents = (*parents, unit)
        if node.node_id in controls:
            for ancestor in parents:
                ancestor.facts.append(
                    CodeFact("control", controls[node.node_id], node.span.start_line)
                )
        siblings = children.get(node.node_id, [])
        if len(siblings) == 3 and siblings[1].token in _COMPARISON_TOKENS:
            fact = CodeFact(
                "comparison", source.slice(node.span), node.span.start_line,
                source.slice(siblings[1].span),
            )
            for ancestor in parents:
                ancestor.facts.append(fact)
        if node.token == "SYMBOL_FUNCTION_CALL":
            symbol = source.slice(node.span)
            for ancestor in parents:
                ancestor.calls[symbol] = None
                ancestor.facts.append(CodeFact("call", symbol, node.span.start_line))
        work.extend((child, parents) for child in reversed(siblings))
    return collected


def parse_r_file(
    root: Path,
    relative_path: str,
    *,
    rscript: str | Path = "Rscript",
    source_version: str | None = None,
    timeout: float = 30.0,
) -> RParseResult:
    """Extract top-level expressions, function literals and outer control regions."""
    path = Path(relative_path)
    if path.is_absolute() or path.drive or ".." in path.parts or path.suffix.lower() != ".r":
        raise ValueError("Expected a repository-relative .R or .r file")
    relative_path = path.as_posix()
    raw = source_bytes(root, relative_path)
    digest = sha256(raw).hexdigest()
    version = source_version or digest
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return RParseResult(relative_path, digest, "encoding_error", detail="Expected UTF-8 source")
    if "\x00" in text:
        return RParseResult(relative_path, digest, "encoding_error", detail="Source contains NUL")

    try:
        parsed = subprocess.run(
            [str(rscript), "--vanilla", "-e", _PARSE_SCRIPT],
            input=text.encode("utf-8"),
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return RParseResult(relative_path, digest, "parser_error", detail=type(exc).__name__)

    if parsed.returncode == 2:
        detail = parsed.stderr.decode("utf-8", errors="replace").splitlines()
        return RParseResult(
            relative_path, digest, "parse_error", detail=detail[-1] if detail else None
        )
    if parsed.returncode != 0:
        return RParseResult(
            relative_path, digest, "parser_error", detail=f"Rscript exited with {parsed.returncode}"
        )

    try:
        collected = _collect_units(_read_nodes(parsed.stdout.decode("utf-8")), SourceText(text))
    except (ValueError, KeyError) as exc:
        return RParseResult(relative_path, digest, "parser_error", detail=str(exc))

    identities: dict[int, str] = {}
    units = []
    for draft, parent in collected:
        span = draft.node.span
        identity = sha256(
            f"{version}\0{relative_path}\0{digest}\0{draft.kind}\0{span}".encode("utf-8")
        ).hexdigest()
        identities[draft.node.node_id] = identity
        units.append(
            CodeUnit(
                unit_id=identity,
                relative_path=relative_path,
                file_sha256=digest,
                span=span,
                kind=draft.kind,
                parent_id=identities[parent] if parent is not None else None,
                source_version=version,
                symbol=draft.symbol,
                parameters=draft.parameters,
                call_candidates=tuple(draft.calls),
                logic_type=draft.logic_type,
                facts=tuple(dict.fromkeys(draft.facts)),
            )
        )
    return RParseResult(relative_path, digest, "ok", tuple(units))
