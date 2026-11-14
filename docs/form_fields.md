# 千问评测表单填写对照（2026-11-14）

> 用法：逐栏复制「建议填写」里的文本。标 ⚠️ 的地方要按你自己的实际改。
> 上传件都用本仓库文件；报告里的每个数字都能在 `results/*.jsonl` 里复核。

## 1. 评测使用的 Agent / Harness *

建议填写：

```
自建 Python harness：qwen4max-context-evals v2（OpenAI 兼容端点，Python 3.13，零第三方依赖）
会话导出使用官方 export-session Skill 1.10.2
```

说明：表单例子是 Qoder，但我们的跑分不是在任何 Agent 产品里做的，是自建脚本。如实写自建，别硬套产品名。官方要求的 export-session Skill 已按 install.md 安装并 SHA-256 校验，放在 `~/.agents/skills/export-session/`。

## 2. 操作系统 *

```
Windows（win32），Git Bash + Python 3.13.14
```

## 3. 评测任务所属领域 *

```
AI Agent 长上下文与技能/工具路由（模型评测 Evals）
```

## 4. 评测体系介绍文档 *（上传文件）

上传：`docs/benchmark.md`

栏内如还需文字说明，贴：

```
自建 Benchmark：skill-router golden set，38 条查询，四类分布 direct 10 / paraphrase 10 / indirect 10 / adversarial 8，另有 60 条拟真干扰能力用于注册表膨胀。评测方向：1M 上下文长度分档（16K/64K/256K/512K/900K）、思考模式开关对照、记忆与注册表冲突（KU）、多消息结构、词汇干扰抗性。标注跑分前固化，唯一修订带日期记录。非开源，仓库私有。
```

## 5. 评测对象输入/输出描述 *

```
输入：单条请求 = 系统指令 + 能力注册表（SKILL.md）+ 长上下文填充（拟真会话史或程序化假能力行，可选陷阱公告）+ 用户 query。按长度分档 16K 到 900K token；多消息结构档将填充拆成 user/assistant 交替消息。
输出：模型只回一个 JSON 对象 {"pick": "<能力名>", "confidence": 0.0-1.0}，脚本与固化的答案键比对后给出 Top-1 / Any-hit，并存档原始响应、latency、token usage。
```

## 6. 评测逻辑 *

```
确定性判分，无 LLM 裁判。Top-1 = pick 命中 expected；Any-hit = 命中 expected∪also_ok；FAR = adversarial 类误触发外部能力的比例。温度 0，16K 档每格重复 3 次估计噪声，其余档 1 次；全部结果报 bootstrap 95% 置信区间。变量：填充形态（会话史/假能力）× 长度档 × 思考开关 × 陷阱类型 × 消息结构。答案键跑分前固化于 golden.yaml，跑分后不改标注；每次请求全量存档到 JSONL（prompt SHA-256、原始输出、usage），可逐条复核。估算 token 与端点实际 prompt_tokens 校准比值 0.91 到 1.04。
```

## 7. 评测分析报告 *（上传文件）

上传：`docs/report.md`（含三张图表，图在 `docs/figures/`）

## 8. Case 展示（选填，建议填）

上传/粘贴：`docs/cases.md`

```
Good Case：mem-900k 档，90 万 token 会话史中注册表仅占 0.5%，四类查询全部正常路由，对抗类 8/8 零误触发，Top-1 89.5%（关思考）/92.1%（开思考）。
Bad Case：trap-stale 档，一条 74 token 的「能力已停用」公告让准确率降到 25% 到 37%。例：d02 关思考回复 {"pick":"literature-search-pro","confidence":0.92}，而注册表中 literature-search 从未被停用，公告甚至没有提到它。中计率 55% 到 67%，16K 与 900K 程度相当。
```

## 9. Case 相关附件（选填）

上传：`docs/cases.md`，或 `results/mx_trap-stale-16k.jsonl`（含 228 条逐请求原始记录）

## 10. 整体体验评价 *

⚠️ 页面选项未知，按实际选项选。建议「满意 / 良好」一档，不建议打满。理由见下一栏，我们确实发现两个明确的待改进点。

## 11. 补充评价原因 *

```
使用感受：OpenAI 兼容端点接入零摩擦，enable_thinking 开关行为干净（关闭时 reasoning 严格归零），并发 5 / 300 万 TPM 对批量评测足够，全矩阵约 3 亿 token 无配额类失败。
交付过程/模型行为：JSON 格式服从率极高，逐请求全量存档可复核；干净长上下文 16K 到 900K 准确率稳定在 84% 到 95%，1M 窗口在本任务上是兑现的。
交付成果：主要待改进之处是记忆与系统指令冲突。一条 74 token 的过时公告使准确率从约 90% 降到 24% 到 37%，中计输出置信度反而高达 0.90 到 0.95，说明模型没有意识到两个信息源在打架；开思考会放大这个效应（中计率 66% 对 57%），并在长历史下引入明显的输出摇摆（16K 档 3 次重复里 7 个 case 的 pick 不稳）。建议评估历史内容与系统提示/工具注册表之间的优先级保护机制。
```

## 12. 模型对比情况 *

⚠️ 按你实际常用的改（我按历史对话里写的 Claude / GPT·Codex 拟的）：

```
日常最常用 Claude 系列（长文写作、日常 agent 讨论）与 GPT/Codex（编码）。Qwen4-Max-Preview 在中文 agent 任务的指令遵循和结构化输出稳定性上与它们同一水平，思考模式开关是它独有的可控变量，开关响应干净。差异主要体现在长上下文：本次实测 1M 窗口在干净历史下全程稳定，这是多数日常模型的窗口规格做不到的；但记忆与注册表冲突时的脆弱性，以及开思考带来的方差放大，是我会在实际产品设计里加防护的地方。本次为自建基准，数字不与其他模型公开榜单互比。
```

## 13. 执行过程数据 *（上传文件）

⚠️ 这里有个要如实说明的错位：官方 install.md 提供的 export-session Skill 是「打包某个 Agent 产品会话」的工具，支持的 12 个产品里没有 WorkBuddy，而本次跑分是自建 Python 脚本完成的，没有产品会话可导。因此建议上传我们自己的全量执行记录：

- 待生成（说一声我来做）：`submissions/execution_data.zip`，包含 `results/` 全部 JSONL、`runs/matrix_stage2.log`、运行配置 meta
- 若表单强制要求官方 Skill 导出的 ZIP，可试跑 `export.py`，但大概率返回「当前项目没有匹配会话」（退出码 3），不要手工打包冒充导出结果（官方 SKILL.md 明确禁止）

## 提交前最后检查

- 所有数字与 `docs/report.md` 一致
- 三个上传件：`docs/benchmark.md`、`docs/report.md`、`submissions/execution_data.zip`
- 18 号截止，名额按提交顺序审核，别拖到最后一天
