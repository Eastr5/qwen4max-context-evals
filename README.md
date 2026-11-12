# qwen4max-context-evals

Qwen4-Max-Preview 评测工作区（千问 2026-11 评测活动）。私有仓库，Benchmark 自建，非开源。

## 核心问题

上下文是预算，不是容器。Qwen4-Max-Preview 给了三个可测的变量：

1. **1M 上下文窗口** —— 把注册表一点点喂满，准确率怎么掉？
2. **思考模式开关** —— 开和关，在长清单路由任务上差多少？（skill-router-v3 上的待验证猜想：思考挤占上下文预算）
3. **图片/视频输入** —— 多模态附件会不会把清单挤掉？

任务本身固定（技能路由），当尺子用。差异归因到模型特性，不归因到任务。

## 评测集

- `evals/golden.yaml`：38 条（direct 10 / paraphrase 10 / indirect 10 / adversarial 8），标注固化，规则写在跑分之前。沿用 skill-router-v3，i06 有一处修订记录。
- `evals/distractors.py`：60 条拟真干扰能力，`--pad N` 注入模拟注册表膨胀。
- `evals/run_eval_v3_baseline.py`：v3 原版 harness，作为方法基线留档。

## 实验矩阵

| 组 | 变量 | 设置 |
|---|---|---|
| A 膨胀曲线 | pad | 0 / 40 / 60（v3 对齐），1M 窗口下另设大 pad 档 |
| B 思考开关 | thinking × pad | off/on × 低/中/高负载，全因子 |
| C 噪声 | repeat | 每格 ≥3 次，报均值与波动 |

指标：Top-1 / Any-hit / FAR（adversarial 误触发率），同 v3。

## 已知限制（写在前面）

- temperature=0 也不保证逐位复现（v3 实测），所以每条响应都存档到 `results/*.jsonl`。
- 单次跑分数字不与其他项目互比。
- 38 条样本量小，结论只谈方向不谈精度。

## 目录

- `evals/` 评测集与 harness
- `results/` 每次运行的 JSONL 存档（prompt sha、原始输出、latency、usage）
- `runs/` 大 pad 档的运行记录
- `cases/` good/bad case 整理（报告用）
- `docs/` benchmark 说明文档、评测分析报告

## 环境变量

```
ROUTER_BASE_URL=   # Qwen4-Max-Preview endpoint
ROUTER_API_KEY=    # 不入库、不入对话
ROUTER_MODEL=qwen4-max-preview
```
