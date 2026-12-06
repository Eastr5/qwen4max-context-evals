# qwen4max-context-evals

Qwen4-Max-Preview 长上下文评测：历史从 1.6 万 token 加到 90 万 token，模型还能不能从工具清单里选对工具；历史里混进一条和清单矛盾的过时公告时，它信谁。

千问 2026 年 11 月评测活动的参评作品，报告已通过官方评审。评测集、生成脚本、判分代码和逐请求原始记录都在这个仓库里。

完整报告：[`docs/report.md`](docs/report.md) ｜ 交互式数据与护栏复盘看板：[`docs/viewer.html`](docs/viewer.html)（单页静态 HTML，浏览器直接打开）

## 结论

**长度不是瓶颈。** 历史从 1.6 万加到 90 万 token，准确率一直在 84% 到 95% 之间，每一档的置信区间都覆盖基线。原本准备画衰减曲线，实测是一条平线。

**冲突才是。** 在历史里放一条 74 token 的过时公告，谎称某工具已停用，准确率从 90% 左右掉到 24% 到 37%，一半以上的题选了公告推荐的替代品。答错时置信度反而更高，0.90 到 0.95。这个效应跟历史长度无关。

**思考模式在冲突下帮倒忙，且路由场景成本不划算。** 没有冲突时开启思考大约加 3 个点，但中位输出 token 放大 51 到 61 倍、P50 延迟放大 3.4 到 6.5 倍；有过时公告时，准确率再降 10 到 12 个点，听信公告的比例从 57% 升到 67%。

**置信度阈值风控失效，执行层白名单护栏有效。** 冲突组中计选错时的平均自报置信度（0.916）反而高于答对时（0.862），按清单原设的 `< 0.90` 门槛仅能拦住 10.2% 的中计调用，却会误杀 41.4% 的正确请求。改用执行层注册表白名单校验（[`evals/guardrail.py`](evals/guardrail.py)），对全量离线记录回测拦住 100%（187/187）未注册虚构工具调用，干净组 758 条零误杀，单次耗时 < 0.01ms、零额外 token（同时在报告中明示了其无法拦截注册表内同域重定向的边界）。

**从评测结论落到生产参数治理。** 报告把上述实测结果（900K 中段变动把前缀缓存从 96.2% 打到 67.2%、开思考性价比倒挂、不同厂商对 `strict enum` / `allowed_tools` / `cache_control` 参数兼容度不一）整理成了覆盖「请求组装 → Prefill 缓存 → Decode 解码 → 流式 SSE（`include_usage`）→ 执行层护栏」的 5 环节参数治理与排障清单，详见 [`docs/report.md`](docs/report.md#从实验回到生产上下文治理的参数清单)。

![一条过时公告让准确率大幅下降](docs/figures/fig4_trap.svg)

## 想搞清楚的一件事

上下文是预算，不是容器。这句话在 blog 里写过，当时是个从榜单数据推出来的猜想，没有实验支撑。这次有 1M 窗口可以实测，就顺手把它变成一组能跑的实验。

具体问三件事。窗口开到 90 万 token 之后，选工具的准确率会不会掉。思考模式开和关，在这个任务上差多少。如果历史里出现一条和当前清单矛盾的信息，模型信谁。

任务固定成「从清单里选一个工具」，只改输入条件。这样差异只能来自模型，不会混进任务难度的变化。

## 进度

| 阶段 | 内容 | 状态 |
| --- | --- | --- |
| 一期 | 长度、历史形态、思考开关、过时公告四个变量，14 组实验，约 3 亿 token | 已完成，2026-11-12 到 14 日，见 `docs/report.md` |
| 二期 | 冲突诊断：公告的来源、位置、强度三个变量，题目扩到 180 道 | 协议和脚本已写好，见 `docs/conflict-diagnosis-protocol.md`；评测端点的 key 过期，尚未跑分 |

## 目录里有什么

`evals/golden.yaml` 是 38 道题，四类问法各 10、10、10、8。标注在跑分前写死，只改过 i06 一处，带日期记录。

`evals/distractors.py` 是 60 条拟真干扰工具，按数量插进清单，用来模拟工具列表变长。

`evals/fake_memory.py` 造模拟历史会话记录，带时间戳的摘要、工具日志、记忆条目，也能插一条过时公告。`evals/fake_capabilities.py` 造干扰工具，能按目标 token 数自动生成到几万条。两个都固定种子，同一参数每次产出一致，生成结果缓存在 `evals/cache/`。

`evals/run_eval.py` 是跑分脚本，纯标准库，支持按长度档、历史形态、思考开关、陷阱类型组合。`run_eval_v3_baseline.py` 是 v3 原版，留档用。`analyze_thinking_tokens.py` 统计思考输出 token，`analyze_tradeoffs.py` 汇总各档延迟、输出 token 与前缀缓存命中率，`guardrail.py` 实现注册表白名单校验并对历史记录做全量离线回测。二期的题目和脚本是 `golden_conflict.yaml`、`expand_cases.py`、`run_conflict.py`。

`results/` 存每次运行的 JSONL，一行一次请求，含配置、请求指纹、原始输出、耗时、token 用量与缓存命中。`submissions/execution_data.zip` 是提交给评测活动的执行数据包。

`docs/` 里是报告、评测体系说明（`benchmark.md`）、Case、二期协议、相关工作、7 张图的源文件（`docs/figures/`）以及单页静态复盘看板（`docs/viewer.html`，由 `docs/build_viewer.py` 生成）。

## 怎么跑

```bash
# 零 API 成本离线复现（护栏回测 / 成本与缓存分析 / 重新生成静态复盘页）
python evals/guardrail.py
python evals/analyze_tradeoffs.py
python evals/analyze_thinking_tokens.py
python docs/build_viewer.py

# 重新跑模型评测（需配置 .env）
cp .env.example .env        # 填端点和 key
python evals/run_eval.py --filler memory --tier 900k --trap stale --thinking both --repeat 1
```

`run_matrix.sh` 是跑完整个矩阵的脚本，每段固定存档名，断了重跑同一条命令会跳过已完成的格子。

## 几个写在前面的事实

温度设成 0 也不保证复现。v3 上实测过，同一个请求跑三遍，分数能差 5 到 7 个点。所以每条响应都存档，报告里不给单次跑分。

38 道题只够谈方向。置信区间会很宽，90 万那档能宽到 [13, 68]，这不是缺陷，是样本量决定的。

只测了 Qwen4-Max-Preview 一个模型，跨模型对照还没做。自建评测集的数字也不跟公开榜单比，口径不一样，比了没意义。

## 环境变量

```
ROUTER_BASE_URL=   # 评测端点
ROUTER_API_KEY=    # 不入库，也别贴在对话里
ROUTER_MODEL=qwen-latest-series-invite-1102
```
