"""Regression tests for semantic authorization, provenance, and cache reuse."""

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock

from deeptutor.services.code_rag.semantics import (
    explain_code_unit,
    semantic_policy,
    semantic_records,
)


class TestCodeSemantics(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name)
        self.kb = self.data / "code-kb"
        self.kb.mkdir()
        self.code = "f <- function(x, cutoff = 17L) x >= cutoff"
        self.metadata = {
            "code_unit_id": "unit-1",
            "code_relative_path": "test.r",
            "code_file_sha256": "digest",
            "code_symbol": "f",
            "code_facts": json.dumps([
                {"kind": "parameter", "text": "x", "line": 4, "operator": ""},
                {"kind": "default", "text": "cutoff = 17L", "line": 4, "operator": ""},
                {"kind": "comparison", "text": "x >= cutoff", "line": 4, "operator": ">="},
            ]),
        }

    async def explain(self, complete, fingerprint="binding-1"):
        return await explain_code_unit(
            self.kb, self.code, self.metadata, model="test-model",
            model_fingerprint=fingerprint, complete=complete,
        )

    async def test_verified_evidence_and_concurrent_cache(self):
        complete = AsyncMock(return_value='{"focus":"comparison","evidence":[3]}')
        first, second = await asyncio.gather(self.explain(complete), self.explain(complete))
        text, metadata = first
        self.assertEqual(text, second[0])
        self.assertIn("x >= cutoff (greater than or equal to)", text)
        self.assertIn("cutoff = 17L", text)
        self.assertIn("parameter: x", text)
        self.assertIn("domain assumptions: unknown", text)
        self.assertEqual(metadata["code_unit_id"], self.metadata["code_unit_id"])
        self.assertFalse(metadata["code_semantic_cache_hit"])
        self.assertTrue(second[1]["code_semantic_cache_hit"])
        self.assertEqual(metadata["code_semantic_model"], "test-model")
        self.assertTrue(metadata["code_semantic_prompt"])
        complete.assert_awaited_once()
        await self.explain(complete, fingerprint="binding-2")
        self.assertEqual(complete.await_count, 2)

    async def test_rejects_unverified_claims_without_caching(self):
        complete = AsyncMock(side_effect=[
            '{"focus":"comparison","evidence":[1]}',
            '{"focus":"comparison","evidence":[9]}',
            '{"focus":"comparison","evidence":[3],"threshold":19}',
            '{"focus":"unknown","evidence":[]}',
        ])
        for _ in range(3):
            with self.assertRaises(ValueError):
                await self.explain(complete)
        result, _ = await self.explain(complete)
        self.assertIn("Purpose unknown", result)
        self.assertIn("cutoff = 17L", result)
        self.assertEqual(complete.await_count, 4)

    async def test_unapproved_digest_fails_before_loading_model(self):
        with self.assertRaisesRegex(ValueError, "not approved"):
            await semantic_records(self.kb, [(self.code, self.metadata)], {"test.r": "different"})

    def test_raw_and_semantic_cannot_mix_in_one_kb(self):
        self.assertIsNone(semantic_policy(self.data, self.kb))
        policy = self.data / "rmc_code_semantics.json"
        policy.write_text(json.dumps({
            "knowledge_bases": {self.kb.name: {"test.r": "digest"}}
        }), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "differs"):
            semantic_policy(self.data, self.kb)

    def test_legacy_raw_snapshot_prevents_switching_representation(self):
        (self.kb / "code_sources").mkdir()
        (self.data / "rmc_code_semantics.json").write_text(json.dumps({
            "knowledge_bases": {self.kb.name: {"test.r": "digest"}}
        }), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "new knowledge base"):
            semantic_policy(self.data, self.kb)
