# Research Method Copilot · RMC

**English** · [简体中文](README.zh-CN.md) · v2.0 Preview

**Find the R code behind a method, check the exact lines, then ask for a targeted change.** RMC helps researchers and graduate students reuse R code with a record of where the answer came from.

[Explore the R implementation](deeptutor/services/code_rag/) · [Inspect the parsed units](evaluation/n5/static_units.json#L318-L390) · [Check the runtime record](evaluation/n4/runtime-result.json)

## What happens at the cutoff?

> Does equality count? Show the source. Rename the function to `rmc_calibration_gate_v2`, change the default to `20L`, and keep caller overrides and both output labels.

Here is the change from the [synthetic source, lines 3–6](evaluation/n5/corpus/rmc-calibration.r#L3-L6) to the [Chat candidate](evaluation/n4/candidate.R).

```diff
-rmc_calibration_gate <- function(reading, cutoff = 17L) {
+rmc_calibration_gate_v2 <- function(reading, cutoff = 20L) {
   if (reading >= cutoff) return("RMC-KITE-592")
   "HOLD"
 }
```

**Yes.** Line 4 uses `>=`. With the new default, `f(19)` returned `HOLD`, `f(20)` returned `RMC-KITE-592`, and `f(18, 17L)` still returned `RMC-KITE-592`. One AST check and nine isolated runtime assertions passed for this candidate. [See all cases, including NA](evaluation/n4/STATIC_RESULT.md).

### Trace the evidence locally

Run this from the repository root in PowerShell with Python 3.11–3.14 and Rscript on PATH, or set `RMC_RSCRIPT` to its full path. This reads a synthetic file through the actual parser. It needs no model, API key or index and never evaluates the input script.

```powershell
@'
from pathlib import Path
import os
from deeptutor.services.code_rag import parse_r_file, read_original

root = Path("evaluation/n5/corpus")
result = parse_r_file(root, "rmc-calibration.r", rscript=os.getenv("RMC_RSCRIPT", "Rscript"))
if result.status != "ok":
    raise SystemExit(result.detail)
for unit in result.units:
    print(unit.kind, unit.unit_id[:8], unit.span.start_line, unit.span.end_line)
    for fact in unit.facts:
        if fact.kind in ("default", "comparison"):
            print(f"  L{fact.line}  {fact.text}")
    if unit.kind == "function":
        print(read_original(root, unit))
'@ | python -B -
```

The function `98d8909a…` covers lines 3–6. Its child `952ea7d5…` covers line 4. Both carry the comparison, so two matching nodes can refer to the same evidence. The demo checks the file hash before reading the function back. In a KB the reader uses a pinned snapshot.

## RMC implementation

| Engineering problem | What RMC adds | Source |
|---|---|---|
| Keep a function and its branch connected | Map the R parse tree to `CodeUnit` records with identity, parent, span and `CodeFact` entries. | [Parser](deeptutor/services/code_rag/r_parser.py) · [Source model](deeptutor/services/code_rag/source.py) |
| Keep an explanation tied to observable code | Let the model select a focus and evidence IDs. Validate the selection against static facts, render controlled text and cache by version. | [Semantics](deeptutor/services/code_rag/semantics.py) |
| Recover the exact implementation | Pin the source bytes, attach metadata and verify SHA-256 and spans on readback. | [Snapshot and indexing](deeptutor/services/code_rag/indexing.py) |
| Carry evidence through retrieval | Adapt the existing LlamaIndex loader, structured TextNode ingestion and result readback. | [Loader](deeptutor/services/rag/pipelines/llamaindex/document_loader.py) · [Ingestion](deeptutor/services/rag/pipelines/llamaindex/ingestion.py) · [Pipeline](deeptutor/services/rag/pipelines/llamaindex/pipeline.py) |

RMC builds on [HKUDS/DeepTutor](https://github.com/HKUDS/DeepTutor). Its Next.js/React UI, FastAPI server, Chat/Agent orchestration, model clients, index publishing and vector/BM25/RRF retrieval provide the application infrastructure. The RMC Web customization covers the project identity and welcome screen. [Change summary](CHANGES.md)

## Architecture

```mermaid
flowchart TD
  File["R file"] --> AST["R AST"] --> Unit["CodeUnit + CodeFact"]
  Unit --> Raw["Raw code"]
  Unit --> Sem["Validated semantic text"]
  Raw --> Node["TextNode"]
  Sem --> Node
  Node --> Embed["Embedding"] --> Index["KB index"]
  Unit --> Source["SHA-256 snapshot"]
  Chat["Chat"] --> Search["Retrieval"]
  Index --> Search
  Search --> Read["Read original lines"]
  Source --> Read
  Read --> Context["Context + messages"] --> Answer["Answer + sources"]
```

**Build.** Upload R → parse functions, top-level expressions and control regions → select raw code or controlled semantic text → embed and publish. Each representation uses a separate KB. PDF and normal text retain the existing pipeline.

**Ask.** Select the KB in Chat → retrieve → read the original lines → assemble context/messages → return an answer and source events. Chat can propose an edit. Running the candidate is a separate review step.

## Run the application

### From source with the RMC interface

Use a clean Python virtual environment, Node.js 22 LTS, npm and R. In PowerShell at the repository root, run the following and open the URL printed by the launcher. The upstream CLI and Python package names are retained for compatibility.

```powershell
python -m pip install -r requirements/full.txt
python -m pip install -e . --no-deps
Push-Location web
npm ci --legacy-peer-deps
Pop-Location
$env:RMC_RSCRIPT = "Rscript"
python -m deeptutor_cli start --dev --no-browser
```

### Backend demo with Docker

The prebuilt image uses the upstream UI. This command mounts **only the RMC backend**. It follows the historical local integration setup and may contact package mirrors to install R. A clean-machine installation of these launch recipes is still unverified.

```powershell
docker pull ghcr.io/hkuds/deeptutor:1.7.3
$backend = (Resolve-Path -LiteralPath .\deeptutor).Path
docker run --pull never -d --name rmc-demo -p 127.0.0.1:3792:3782 `
  --mount "type=bind,source=$backend,target=/app/deeptutor,readonly" `
  --mount "type=volume,source=rmc-demo-data,target=/app/data" `
  -e DEEPTUTOR_APT_PACKAGES=r-base-core -e RMC_RSCRIPT=Rscript `
  ghcr.io/hkuds/deeptutor:1.7.3
docker exec rmc-demo Rscript --version
```

Wait for startup, check the R version, then open `http://127.0.0.1:3792`.

### Configure a synthetic KB

1. In Settings, configure your Chat and Embedding providers and the matching vector dimension. Requests may cost money. Changing the embedding binding may require rebuilding.
2. Select LlamaIndex, create a raw KB and upload [rmc-calibration.r](evaluation/n5/corpus/rmc-calibration.r). Select that KB and ask the question above.
3. For semantic mode, create a **separate, empty** KB. Before uploading, allowlist the internal KB directory, exact canonical path and file hash in the runtime `data/rmc_code_semantics.json`. Never overwrite the raw KB's mode marker.

```json
{"knowledge_bases":{"<new-semantic-kb-directory>":{"rmc-calibration.r":"8ce6d8f8506c1e9622d292ed5fe0b7577b3b09bef6072fed0c8c374bc73f8af5"}}}
```

The historical upload used a lowercase extension. Confirm permission before sending any code to a provider. Use the supplied synthetic data for the demo.

## Verification and limitations

| Scope | Evidence |
|---|---|
| Ingestion and retrieval | Historical acceptance covered ordinary documents, structured R and a synthetic semantic KB with persistence and retrieval. |
| Offline regression | [11 checks passed on the development baseline](evaluation/offline-tests.txt). Six parser/readback tests were repeated on the exported snapshot. Five mocked semantic tests stalled during asyncio startup in the restricted Windows environment. |
| Candidate generation | [One reviewed candidate](evaluation/n4/STATIC_RESULT.md) passed the AST gate and nine runtime assertions in isolated R 4.4.2. |
| Retrieval and generation benchmark | [Five synthetic files, 14 units, 12 questions, three paired tasks](evaluation/n5/RUNBOOK.md). Formal runs are pending. |

Planned at Top-K 5: A uses ordinary chunks and raw vectors, B uses structural units and raw vectors, C uses structural units and semantic vectors, D reuses the C index with hybrid retrieval. Compare unique-evidence Recall@K, MRR, latency and failures. No performance gain has been established.

### Reproduce offline checks

The semantic tests mock completions. The last command block performs static checks only. For the reviewed example, see the [isolated runtime instructions](evaluation/n4/STATIC_RESULT.md#reproduce-the-isolated-check).

```powershell
python -B -m unittest discover -s tests/services -p "test_code_rag_*.py" -v

Push-Location evaluation/n4
$env:RMC_STATIC_ONLY = "1"
Rscript --vanilla test_gate.R candidate.R
Remove-Item Env:RMC_STATIC_ONLY
Pop-Location
```

The R parser captures syntactic facts. It cannot establish scientific validity or cross-file semantics. The candidate expects finite numeric scalars but does not enforce that contract. A comparison with `NA` produces `NA`, which causes an error when passed to `if`. Never run arbitrary generated code without review.

## Attribution and license

Adapted from [HKUDS/DeepTutor v1.7.3](https://github.com/HKUDS/DeepTutor/tree/4c1e000d8563c5ac3b231baaaf149dc4dc4d2406). RMC development baseline `a889579cdaedd2ad7bb24af718fc838df9be489a`. This public snapshot has its own history.

Apache-2.0 · [License](LICENSE) · [Notice](NOTICE) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Upstream README and acknowledgements](UPSTREAM_README.md)
