# Research Method Copilot · RMC

[English](README.md) · **简体中文** · v2.0 预览版

**从科研 R 代码里找到方法的原始实现，核对具体行号，再按研究需求修改。** RMC 面向需要理解、复用和改写他人代码的研究人员与研究生。

[阅读 R 处理模块](deeptutor/services/code_rag/) · [查看真实解析记录](evaluation/n5/static_units.json#L318-L390) · [查看隔离运行记录](evaluation/n4/runtime-result.json)

## 刚好等于阈值时，代码会怎么走？

> 读数刚好等于阈值时会返回什么？请给出源文件和行号。把函数改名为 `rmc_calibration_gate_v2`，默认阈值改为 `20L`，保留调用者指定阈值的能力和两个返回标签。

对照[合成源文件第 3–6 行](evaluation/n5/corpus/rmc-calibration.r#L3-L6)和 [Chat 生成的候选代码](evaluation/n4/candidate.R)，只有函数名和默认值发生了变化。

```diff
-rmc_calibration_gate <- function(reading, cutoff = 17L) {
+rmc_calibration_gate_v2 <- function(reading, cutoff = 20L) {
   if (reading >= cutoff) return("RMC-KITE-592")
   "HOLD"
 }
```

**等于阈值时返回 `RMC-KITE-592`。** 依据是第 4 行的 `>=`。隔离运行中，候选函数 `f(19)` 返回 `HOLD`，`f(20)` 返回 `RMC-KITE-592`。传入 `f(18, 17L)` 时，调用者指定的阈值生效，结果仍为 `RMC-KITE-592`。该候选通过了 1 项 AST 检查和 9 项运行断言。[查看含 NA 在内的全部用例](evaluation/n4/STATIC_RESULT.md)

### 在本地查看证据

在仓库根目录用 PowerShell 运行以下示例。需要 Python 3.11–3.14 和可从 PATH 调用的 Rscript，也可将 `RMC_RSCRIPT` 设为其完整路径。示例直接使用项目解析器，无需模型、密钥或索引，仅读取合成文件，不执行输入脚本。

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

输出中的函数单元 `98d8909a…` 覆盖第 3–6 行，子逻辑块 `952ea7d5…` 覆盖第 4 行。两者都包含同一个比较表达式。检索到两个节点，可能只找到一条证据。示例在回读函数前校验文件哈希，知识库中的回读则使用固定快照。

## RMC 的技术实现

| 工程问题 | 本项目的实现 | 代码入口 |
|---|---|---|
| 如何保留函数与内部分支的关系？ | 从 R 语法树提取 `CodeUnit`，记录身份、父子关系、源码范围和 `CodeFact` 静态事实。 | [解析器](deeptutor/services/code_rag/r_parser.py) · [来源模型](deeptutor/services/code_rag/source.py) |
| 如何约束模型对代码的解释？ | 模型选择解释焦点和证据 ID，程序对照静态事实校验，再按规则生成解释文本并按版本缓存。 | [受控语义增强](deeptutor/services/code_rag/semantics.py) |
| 如何确保检索后能找回原始实现？ | 固定源码快照，写入来源元数据，回读时检查 SHA-256 和位置范围。 | [快照与索引](deeptutor/services/code_rag/indexing.py) |
| 如何接入现有检索链？ | 适配 LlamaIndex 的文件加载、结构化 TextNode 入库和检索结果回读。 | [文档加载](deeptutor/services/rag/pipelines/llamaindex/document_loader.py) · [入库](deeptutor/services/rag/pipelines/llamaindex/ingestion.py) · [检索](deeptutor/services/rag/pipelines/llamaindex/pipeline.py) |

项目基于 [HKUDS/DeepTutor](https://github.com/HKUDS/DeepTutor) 二次开发。Next.js/React 前端、FastAPI 服务、Chat/Agent 编排、模型客户端、索引发布及向量、BM25、RRF 检索能力沿用上游。RMC 对 Web 端的调整集中在项目标识和欢迎界面。[查看改动说明](CHANGES.md)

## 架构与数据流

```mermaid
flowchart TD
  File["R 源文件"] --> AST["R 语法树"] --> Unit["CodeUnit + CodeFact"]
  Unit --> Raw["原代码"]
  Unit --> Sem["受控语义解释"]
  Raw --> Node["TextNode"]
  Sem --> Node
  Node --> Embed["Embedding"] --> Index["知识库索引"]
  Unit --> Source["SHA-256 快照"]
  Chat["Chat"] --> Search["检索"]
  Index --> Search
  Search --> Read["回读原始代码行"]
  Source --> Read
  Read --> Context["上下文与消息"] --> Answer["回答与来源"]
```

**知识库构建。** 上传 R 文件 → 静态解析函数、顶层表达式和控制块 → 选用原代码或受控解释 → 向量化并发布索引。两种表示分别建库。PDF 和普通文本沿用原流程。

**知识库应用。** 在 Chat 选择知识库 → 检索 → 回读原文 → 组装上下文与消息 → 返回回答和来源事件。候选代码由已有 Chat 生成，运行前需另行审查。

## 启动项目

### 从源码启动 RMC 界面

准备独立 Python 虚拟环境、Node.js 22 LTS、npm 和 R。在仓库根目录用 PowerShell 执行以下命令，打开启动器输出的地址。为保持兼容，命令行入口和 Python 包沿用上游名称。

```powershell
python -m pip install -r requirements/full.txt
python -m pip install -e . --no-deps
Push-Location web
npm ci --legacy-peer-deps
Pop-Location
$env:RMC_RSCRIPT = "Rscript"
python -m deeptutor_cli start --dev --no-browser
```

### 用 Docker 演示后端

预构建镜像使用上游界面，以下命令**只挂载 RMC 后端**。这套配置沿用历史本地集成方式，安装 R 时可能访问软件包镜像。两种启动方式均待在全新环境完整复验。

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

等待启动完成，确认 R 版本后访问 `http://127.0.0.1:3792`。

### 使用合成数据建库

1. 在设置中配置 Chat 和 Embedding 服务，核对向量维度。请求可能产生费用，更改模型绑定可能需要重建索引。
2. 选择 LlamaIndex，创建原代码库，上传 [rmc-calibration.r](evaluation/n5/corpus/rmc-calibration.r)。在 Chat 选中这个库，尝试开头的问题。
3. 若要启用语义增强，另建**独立空库**。上传前，在运行目录的 `data/rmc_code_semantics.json` 填写知识库内部目录名、规范化后的文件路径和文件哈希。不要覆盖原代码库的模式标记。

```json
{"knowledge_bases":{"<new-semantic-kb-directory>":{"rmc-calibration.r":"8ce6d8f8506c1e9622d292ed5fe0b7577b3b09bef6072fed0c8c374bc73f8af5"}}}
```

历史上传记录的扩展名被规范为小写。发送代码给模型服务前应确认资料授权，演示请使用仓库内的合成数据。

## 验证结果与限制

| 范围 | 已有证据 |
|---|---|
| 入库与检索 | 普通文档、结构化 R 代码、合成 R 语义库的持久化与检索已有历史验收记录。 |
| 离线回归 | [开发基线 11 项专项测试通过](evaluation/offline-tests.txt)。公开快照复验通过 6 项解析和回读测试，另 5 项模拟语义测试在受限 Windows 环境初始化 asyncio 时阻塞。 |
| 候选生成 | [一个经审查的合成候选](evaluation/n4/STATIC_RESULT.md)在隔离的 R 4.4.2 环境通过 AST 检查和 9 项运行断言。 |
| 检索与生成评测 | [已准备 5 个合成文件、14 个结构单元、12 道检索题和 3 对生成任务](evaluation/n5/RUNBOOK.md)。正式实验暂缓。 |

计划固定 Top-K 为 5。A 组为普通切分与原代码向量检索，B 组切换为结构化切分，C 组进一步使用受控语义表示，D 组复用 C 组索引并切换为混合检索。拟按去重证据计算 Recall@K、MRR，记录耗时及失败案例。目前没有性能提升结论。

### 复验离线检查

语义测试使用模拟模型响应。后半段命令只做静态检查。获准的合成候选另有[隔离运行说明](evaluation/n4/STATIC_RESULT.md#reproduce-the-isolated-check)。

```powershell
python -B -m unittest discover -s tests/services -p "test_code_rag_*.py" -v

Push-Location evaluation/n4
$env:RMC_STATIC_ONLY = "1"
Rscript --vanilla test_gate.R candidate.R
Remove-Item Env:RMC_STATIC_ONLY
Pop-Location
```

静态语法事实无法证明科研方法有效，也无法完整解释跨文件依赖。示例候选预期接收有限数值标量，未显式校验该约束。与 `NA` 比较的结果为 `NA`，随后传入 `if` 才会报错。请勿直接运行未经审查的生成代码。

## 上游与许可

基于 [HKUDS/DeepTutor v1.7.3](https://github.com/HKUDS/DeepTutor/tree/4c1e000d8563c5ac3b231baaaf149dc4dc4d2406) 开发。RMC 开发基线为 `a889579cdaedd2ad7bb24af718fc838df9be489a`，公开快照具有独立的提交历史。

Apache-2.0 · [许可证](LICENSE) · [声明](NOTICE) · [第三方说明](THIRD_PARTY_NOTICES.md) · [上游 README 与致谢](UPSTREAM_README.md)
