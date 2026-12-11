# qwen4max-context-evals：从上下文工程到上下文污染，再到上下文治理

以 **Qwen4-Max-Preview（1M 上下文）** 为主测对象、**DeepSeek-V4.1-Flash（16K / 256K）** 为异厂对照，完整梳理了现代 Agent 的**上下文工程框架与局限**、跨模型实测定位了长会话中的**上下文污染（误导性历史/Memory 冲突）**，并落地验证了**分层上下文治理与执行层护栏方案**。

本项目一期为千问 2026 年 11 月评测活动参评作品（报告已通过官方评审），后续补齐了异厂跨模型对照（304 条请求），全库累计 **2,005 条逐请求存档、约 4.01 亿 prompt tokens**，以及本地响应回放护栏验证、延迟与前缀缓存账本及单文件报告网页。

- 单文件报告网页（已上线 GitHub Pages）：https://eastr5.github.io/qwen4max-context-evals/（源码 [`docs/index.html`](docs/index.html)）
- 交互式评测与护栏复盘看板（1,516 条双模型逐请求检索）：https://eastr5.github.io/qwen4max-context-evals/viewer.html（源码 [`docs/viewer.html`](docs/viewer.html)）
- 架构与产品总纲 Markdown：[`docs/context-governance.md`](docs/context-governance.md)
- 一期官方过审实验报告 Markdown：[`docs/report.md`](docs/report.md)

## 三段式核心结论

### 1. 上下文工程：主流 Agent 的瓶颈已不在单轮 Prompt，而在多轮上下文与参数治理
在云端内置工具、本地私有工具、多步循环（Agent Loop）与人工审批（HITL）并存的生产架构里，AI 应用层每轮重发长历史，同时面对前缀缓存易击穿、动态工具权限与缓存冲突、各家模型对 `strict enum` / `allowed_tools` / `cache_control` 参数支持碎片化等工程局限（详见 [`docs/context-governance.md`](docs/context-governance.md) 第一部分）。

### 2. 上下文污染：长度本身不是瓶颈，一条 74 token 过时历史在双模型上同步击穿路由
- **长度平线**：干净历史下，Qwen4-Max 从 1.6 万加到 90 万 token 稳定在 **84%–95%**；异厂对照 DeepSeek-V4.1-Flash 在 16K 与 256K（关思考）均为 **92.1%**；高词汇重叠假工具完全不起作用。
- **误导性历史污染（跨模型几乎重合）**：中段插入 74 token 过时公告后，Qwen4-Max 跌至 **35.1%–36.8%（关）/ 25.0%–25.4%（开）**，DeepSeek-V4.1-Flash 在 16K 和 256K 同步跌至 **34.2%（关）/ 23.7%（开）**，两家模型均有 **55%–67%** 的题选了虚构的 `*-pro` 工具。
- **三个跨模型共性发现**：① **置信度倒挂**（Qwen 错 0.916 > 对 0.862；DeepSeek 错 0.897 > 对 0.772）；② **思考模式在冲突下再降 ~10pt**（且路由场景输出放大数十倍）；③ **中段污染击穿前缀缓存**（Qwen 900K 从 96.2% 跌至 67.2%，DeepSeek 256K 从 97.5% 跌至 66.6%）。

### 3. 上下文治理：用确定性准入与三层防护取代失效的置信度门槛
- **传统置信度门槛在冲突下反向失效**：原清单沿用传统路由设定的 `confidence < 0.90` 分流门槛，在双模型全部 453 条带置信度冲突记录上仅拦住 **16.1%**（45/279）的中计调用，却会反向误杀 **45.9%**（67/146）的正确请求。
- **三层治理方案**：① **接口与参数层**（固定全量清单保前缀缓存、路由默认关思考、流式强制开 `stream_options.include_usage: true`、支持时用 `strict enum` / `allowed_tools`）；② **执行层确定性底线与分级审批**（[`evals/guardrail.py`](evals/guardrail.py) 动态解析 54 项注册表做底模无关的白名单校验，在 `< 0.01ms` 内作为确定性底线拦住全部 280 条未注册虚构工具、干净组 910 条 0 误杀，并配合“剥离脏历史纯净重问 + HITL 高危人工审批 + RBAC 角色隔离”应对白名单拦不住的名单内张冠李戴）；③ **记忆与评测运营层**（拦截日志回流清理过期记忆，发布前回归四项门禁指标）。

![一条过时公告让准确率大幅下降](docs/figures/fig4_trap.svg)

## 想搞清楚的一件事

上下文是预算，不是容器。这句话在 blog 里写过，当时是个从榜单数据推出来的猜想，没有实验支撑。这次有 1M 窗口可以实测，就顺手把它变成一组能跑的实验。

具体问三件事。窗口开到 90 万 token 之后，选工具的准确率会不会掉。思考模式开和关，在这个任务上差多少。如果历史里出现一条和当前清单矛盾的信息，模型信谁。

任务固定成「从清单里选一个工具」，只改输入条件。这样差异只能来自模型，不会混进任务难度的变化。

## 进度

| 阶段 | 内容 | 状态 |
| --- | --- | --- |
| 一期 | Qwen4-Max-Preview：长度、历史形态、思考开关、过时公告四个变量，14 组实验，约 3.66 亿 token | 已完成，2026-11-12 到 14 日，见 `docs/report.md` |
| 跨模型对照 | DeepSeek-V4.1-Flash：16K / 256K 干净 vs 过时公告，4 组 304 次请求，约 3,490 万 token | 已完成，2026-12-07，核心规律全部复现，见 `docs/index.html` 与 `results/xmodel_ds41f_*.jsonl` |
| 二期 | 冲突诊断：公告的来源、位置、强度三个变量，题目扩到 180 道 | 协议和脚本已写好（断点续跑已修复），见 `docs/conflict-diagnosis-protocol.md`；待新额度跑分 |

## 目录里有什么

`evals/golden.yaml` 是 38 道题，四类问法各 10、10、10、8。标注在跑分前写死，只改过 i06 一处，带日期记录。

`evals/distractors.py` 是 60 条拟真干扰工具，按数量插进清单，用来模拟工具列表变长。

`evals/fake_memory.py` 造模拟历史会话记录，带时间戳的摘要、工具日志、记忆条目，也能插一条过时公告。`evals/fake_capabilities.py` 造干扰工具，能按目标 token 数自动生成到几万条。两个都固定种子，同一参数每次产出一致，生成结果缓存在 `evals/cache/`。

`evals/run_eval.py` 是跑分脚本，纯标准库，支持按长度档、历史形态、思考开关、陷阱类型组合。`run_eval_v3_baseline.py` 是 v3 原版，留档用。`analyze_thinking_tokens.py` 统计思考输出 token，`analyze_tradeoffs.py` 汇总各档延迟、输出 token 与前缀缓存命中率，`guardrail.py` 实现注册表白名单校验并对历史记录做全量离线回测。二期的题目和脚本是 `golden_conflict.yaml`、`expand_cases.py`、`run_conflict.py`。

`results/` 存每次运行的 JSONL，一行一次请求，含配置、请求指纹、原始输出、耗时、token 用量与缓存命中。`submissions/execution_data.zip` 是提交给评测活动的执行数据包。

`docs/` 里是单文件报告网页（`index.html`，由 `build_report_page.py` 内联 7 张图生成）、单页交互复盘看板（`viewer.html`，由 `build_viewer.py` 生成）、总纲文档（`context-governance.md`）、实验报告（`report.md`）、评测体系说明（`benchmark.md`）、Case、二期协议、相关工作及 7 张图源文件（`docs/figures/`）。

## 怎么跑

```bash
# 零 API 成本离线复现（护栏回测 / 成本与缓存分析 / 重新生成静态复盘页）
python evals/guardrail.py
python evals/analyze_tradeoffs.py
python evals/analyze_thinking_tokens.py
python docs/build_viewer.py
python docs/build_report_page.py

# 重新跑模型评测（需配置 .env）
cp .env.example .env        # 填端点和 key
python evals/run_eval.py --filler memory --tier 900k --trap stale --thinking both --repeat 1
```

`run_matrix.sh` 是跑完整个矩阵的脚本，每段固定存档名，断了重跑同一条命令会跳过已完成的格子。

## 几个写在前面的事实

温度设成 0 也不保证复现。v3 上实测过，同一个请求跑三遍，分数能差 5 到 7 个点。所以每条响应都存档，报告里不给单次跑分。

38 道题只够谈方向。置信区间会很宽，90 万那档能宽到 [13, 68]，这不是缺陷，是样本量决定的。

已完成 Qwen4-Max-Preview（16K–900K）与 DeepSeek-V4.1-Flash（16K / 256K）双模型跨厂商对照。自建评测集的数字不跟公开榜单比，口径不一样，比了没意义。

## 环境变量

```
ROUTER_BASE_URL=   # 评测端点
ROUTER_API_KEY=    # 不入库，也别贴在对话里
ROUTER_MODEL=qwen-latest-series-invite-1102
```
