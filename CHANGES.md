# RMC changes relative to DeepTutor v1.7.3

Upstream: HKUDS/DeepTutor, commit 4c1e000d8563c5ac3b231baaaf149dc4dc4d2406.

RMC added five files under deeptutor/services/code_rag and modified three existing LlamaIndex files: document_loader.py (R-aware loading), ingestion.py (structured TextNodes and code-specific embedding), pipeline.py (retrieval source readback). RMC also added two dedicated test files and adapted test_llamaindex_ingestion.py. The original project remains credited and its root and nested licensing files must be retained unchanged.

The public README and synthetic evaluation material are documentation and test artifacts prepared for the portfolio release. They are not separate production business modules. The private project planning and historical operations notes are excluded from the proposed public snapshot.

## Release packaging

This preview is an independent source snapshot, not a copy of the private Git history. Internal RMC planning and operations documents are excluded. The original README is preserved as UPSTREAM_README.md. Upstream GitHub Actions workflows are preserved under docs-for-dev/upstream-workflows/ (not active in this repository) to avoid running upstream release/CI automation on the portfolio repository. Four adapted backend and test files have prominent RMC change notices; the notices do not change execution behavior.

The release attributes enforce LF for hashed R fixtures and truth JSONL to preserve SHA-256 across Windows/Linux checkout.

## RMC Web identity and bilingual documentation

The RMC preview adds a project mark, page metadata, a research-oriented Chat greeting and branding in the mobile, sidebar, workspace and session loading views. Corresponding edits cover the English and Chinese app catalogs, the private Web package name and its root lockfile entries. Dependencies, upstream Python imports, CLI commands and runtime configuration names are unchanged.

[English](README.md) and [简体中文](README.zh-CN.md) include a local parse-and-readback walkthrough and link to the same synthetic acceptance records. The prebuilt upstream container does not include these Web source edits.
