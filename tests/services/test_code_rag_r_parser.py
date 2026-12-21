"""N2 source-span and static parsing regressions."""

from pathlib import Path
import json
import os
import shutil
from tempfile import TemporaryDirectory
import unittest

from deeptutor.services.code_rag import parse_r_file, read_original
from deeptutor.services.code_rag.indexing import load_code_units, read_code_evidence

_RSCRIPT = os.environ.get("RMC_RSCRIPT") or shutil.which("Rscript")


@unittest.skipUnless(_RSCRIPT, "Set RMC_RSCRIPT or add Rscript to PATH")
class TestRParser(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "sample.R"

    def parse(self, content):
        self.path.write_bytes(content.encode("utf-8"))
        return parse_r_file(self.root, self.path.name, rscript=_RSCRIPT)

    def test_functions_controls_and_source_spans(self):
        result = self.parse(
            'message_text <- "测试\t}"; calc <- function(x, cutoff = 2L) {\r\n'
            "\t# a closing brace } in a comment\r\n"
            "\tif (x >= cutoff) {\r\n"
            "\t  nested <- \\(y) y + 1L\r\n"
            "\t  nested(x)\r\n"
            "\t} else 0L\r\n"
            "}\r\n"
            "z <- calc(3L)\r\n"
        )
        self.assertEqual(result.status, "ok", result.detail)
        text, calc, logic, nested, call = result.units
        self.assertEqual(text.kind, "top_level")
        self.assertEqual(calc.symbol, "calc")
        self.assertEqual(calc.parameters, ("x", "cutoff"))
        self.assertEqual((calc.span.start_line, calc.span.end_line), (1, 7))
        self.assertEqual(logic.logic_type, "if")
        self.assertEqual(logic.parent_id, calc.unit_id)
        self.assertEqual(nested.symbol, "nested")
        self.assertEqual(nested.parameters, ("y",))
        self.assertEqual(nested.parent_id, logic.unit_id)
        self.assertEqual(calc.call_candidates, ("nested",))
        self.assertEqual(call.call_candidates, ("calc",))
        self.assertEqual(read_original(self.root, nested), "nested <- \\(y) y + 1L")
        self.assertTrue(read_original(self.root, calc).startswith("calc <- function"))
        self.assertIn("\r\n\t# a closing brace", read_original(self.root, calc))
        self.assertEqual(read_original(self.root, call), "z <- calc(3L)")

    def test_assignment_forms_and_parse_only(self):
        content = (
            "first = function(a) a\n"
            "(function(b) b) -> second\n"
            "lapply(1:2, function(value) value^2)\n"
            'stop("would fail if evaluated")\n'
        )
        result = self.parse(content)
        self.assertEqual(result.status, "ok", result.detail)
        functions = [unit for unit in result.units if unit.kind == "function"]
        self.assertEqual([unit.symbol for unit in functions], ["first", "second", None])
        self.assertEqual(read_original(self.root, functions[1]), "(function(b) b) -> second")
        self.assertEqual(result, self.parse(content))

    def test_malformed_source_and_changed_file_are_rejected(self):
        result = self.parse("f <- function(x) {")
        self.assertEqual(result.status, "parse_error")
        self.assertEqual(result.units, ())
        self.assertIn("unexpected end of input", result.detail)
        valid = self.parse("f <- function(x) x\n")
        self.path.write_bytes(b"f <- function(x) 2*x\n")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            read_original(self.root, valid.units[0])

    def test_comments_bom_and_unsupported_encoding(self):
        self.assertEqual(self.parse("# comment only\n").units, ())
        result = self.parse("\ufefff <- function(x) x\n")
        self.assertEqual(result.status, "ok", result.detail)
        self.assertEqual(read_original(self.root, result.units[0]), "f <- function(x) x")
        self.path.write_bytes(b"x <- '\xff'")
        result = parse_r_file(self.root, self.path.name, rscript=_RSCRIPT)
        self.assertEqual(result.status, "encoding_error")

    def test_rejects_outside_paths_and_reports_unavailable_parser(self):
        self.path.write_bytes(b"x <- 1")
        with self.assertRaisesRegex(ValueError, "repository-relative"):
            parse_r_file(self.root, "../sample.R", rscript=_RSCRIPT)
        result = parse_r_file(self.root, self.path.name, rscript=self.root / "missing-Rscript")
        self.assertEqual(result.status, "parser_error")
        self.assertEqual(result.units, ())

    def test_index_metadata_reads_pinned_snapshot(self):
        directory = self.root / "raw" / "nested"
        directory.mkdir(parents=True)
        source = directory / "function.R"
        code = "threshold <- function(x) {\n  x >= 2L\n}"
        source.write_bytes((code + "\n").encode())
        records = load_code_units(self.root, source, _RSCRIPT)
        [(text, metadata)] = records
        self.assertEqual(text, code)
        facts = json.loads(metadata["code_facts"])
        self.assertIn(
            {"kind": "comparison", "text": "x >= 2L", "line": 2, "operator": ">="}, facts
        )
        self.assertEqual(records, load_code_units(self.root, source, _RSCRIPT))

        source.write_bytes(b"threshold <- function(x) x >= 8L\n")
        original, evidence = read_code_evidence(self.root, metadata)
        self.assertEqual(original, code)
        self.assertEqual(evidence["relative_path"], "nested/function.R")
        self.assertEqual((evidence["start_line"], evidence["end_line"]), (1, 3))
        self.assertEqual(evidence["source_digest"], metadata["code_file_sha256"])
        self.assertEqual(evidence["symbol"], "threshold")

        with self.assertRaisesRegex(ValueError, "Invalid code source path"):
            read_code_evidence(self.root, {**metadata, "code_relative_path": "../function.R"})
        snapshot = self.root / "code_sources" / f"{evidence['source_digest']}.R"
        snapshot.write_bytes(b"changed snapshot")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            read_code_evidence(self.root, metadata)
        source.unlink()
        with self.assertRaises(FileNotFoundError):
            read_code_evidence(self.root, metadata)
