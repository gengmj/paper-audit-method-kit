# Paper Audit Method Kit

仅依赖 Python 3.10+ 标准库的轻量级插件，用于 **Python 验算审计的本地演练、历史已复跑方法卡的检索复用、离线双轨排程，以及提交前的 AST 防空跑校验**。插件本身不联网、不领取、不提交，也不执行论文脚本。

[上游 `lizaixi01/paper-audit-desk`](https://github.com/lizaixi01/paper-audit-desk#计分) 自 2026-12-10 起停收 Python 审计、仅计 Lean 分；自 2026-12-12 起采用 [Lean 单包提交与平台自动复核](https://github.com/lizaixi01/paper-audit-desk/blob/main/docs/LEAN_PROCESS.md)。本仓库保留旧双轨排程模型供离线使用，不复刻现行榜单。Lean 4 定理库、Agent 记忆 Skill 和 NL↔Lean 语义审计语料见配套仓库 [`gengmj/rsi-math-method-loop`](https://github.com/gengmj/rsi-math-method-loop)。

## 仓库目录与模块清单

| 路径 | 职责 |
| --- | --- |
| [`audit_kit/optimizer.py`](audit_kit/optimizer.py) | 双轨得分机会排序（`rank_optimal_candidates`）和 Lean 队列排序（`rank_lean_queue`）。 |
| [`audit_kit/methods.py`](audit_kit/methods.py) | 历史已验证方法卡检索（`retrieve_audit_methods`，排除同篇以防照搬）、提示拼装（`format_method_hints`）和可信机器人反馈回写（`writeback_verified_submission`、`seed_from_runs`）。 |
| [`audit_kit/validator.py`](audit_kit/validator.py) | Python AST 防空跑校验（`check_non_trivial_script`），拦截语法错误和空跑脚本。 |
| [`audit_kit/cli.py`](audit_kit/cli.py) | 六个子命令：`rank`、`lean-queue`、`prompt`、`validate`、`seed`、`writeback`。 |
| [`methods/library.json`](methods/library.json)、[`methods/schema.json`](methods/schema.json) | 经机器人复跑确认的历史方法快照及其 JSON Schema；按篇存卡，`source` 可回查原提交。 |
| [`tests/test_kit.py`](tests/test_kit.py) | 9 项标准库单元测试，覆盖并发写锁、复跑证据门禁、排程分档和 AST 校验等。 |

## 本地用法

在仓库根目录运行。`rank` 读取本地 `data/` 下同一批次的 `tasks.json`、`claims.json`、`submissions.json` 和 `lean_queue.json`；`lean-queue` 只需其中的 `tasks.json` 和 `lean_queue.json`。将 `your-user` 换成快照中的参与者标识。

```text
python -m audit_kit.cli rank data --user your-user --limit 10
python -m audit_kit.cli lean-queue data --user your-user
python -m audit_kit.cli prompt task.json claims_entry.json
python -m audit_kit.cli validate result.json
python -X utf8 -m unittest discover -s tests -v
```

`task.json` 是任务列表中的单条对象；`claims_entry.json` 是对应的领取记录，没有则使用内容为 `{}` 的 JSON 文件。`validate` 检查所有 `fail` 和附脚本的 `pass`，输出未通过校验的结论标签；若名单非空，退出码为 1。该检查只看脚本结构，不能代替宿主检查或隔离复跑，也不判断数学正确性。

仅在整理历史复跑记录时使用以下命令；它们可能更新本地方法库：

```text
python -m audit_kit.cli seed ../runs ../state.json
python -m audit_kit.cli writeback task.json result.json trusted-bot-comment.txt
```

## 离线排序读法

本地模型的倍率 `b`：引用数 ≥100 为 3，50–99 为 2，否则为 1。`rank` 排除当前用户已审、已满三位审计人、状态不是 `check` 的已有领取记录，以及宿主显式排除的论文；CLI 可用 `--topic` 限定方向。按以下三档依次输出，档内按优先值降序，同分按论文编号：

1. **待交叉复核**：取历史候选线索的最高 `fail` 档分 `S`（实质性 10、轻微 3、笔误 1，无线索为 0）。线索机会 `C = S × b`，Lean 潜力 `L = 30 × b`（最高档为实质性）或 `3 × b`（其余）。优先值为 `100 × C + L + 0.01 × 引用数`。
2. **高赏金新论文**（`b ≥ 2`）：优先值为 `1000 × b × 方向权重 + 引用数`。
3. **常规新论文**：优先值为 `100 × 方向权重 + 引用数`。

`code / seq / graph / nt / alg / other` 的方向权重依次为 `1.35 / 1.30 / 1.25 / 1.20 / 1.05 / 0.90`。新论文的线索机会为 0；`lean-queue` 仅列排队条目，按 `30 × b` 降序、同分按论文编号和结论标签排序，`mine` 表示当前用户是否参与。潜力只用于排序，不是实际积分，同篇多条上限不可累加。

## 宿主接入

将本仓库根目录加入宿主的 `sys.path` 后，用 `from audit_kit import optimizer, methods, validator` 导入所需模块。宿主继续负责领取、互斥、配额和提交去重；接入点可按需选用：

- **排程**：向 `rank_optimal_candidates` 传入四份解析后的快照、当前用户及可选的方向和排除集。
- **构造提示**：`retrieve_audit_methods` 按方向及标题、摘要、推荐理由、复核标签匹配，默认取分数 ≥3 的前两张异篇卡；`format_method_hints` 将其拼成最多 900 字符的提示，供按本篇定义独立重算。
- **提交前预检**：调用 `check_non_trivial_script` 在本地拦截语法错误和仅打印字面量之类的空跑脚本。
- **归档历史复跑**：只向 `writeback_verified_submission` 传入来源可信的机器人回复。插件核对论文号、回复首行、结论标签、状态、严重度与复跑勾选，并在跨进程锁内按篇合并、原子替换。`seed` 还会核对历史 `meta.json`、`result.json` 与 `state.json` 的提交记录；待处理、退回或仅通过本地检查的结果不能作为复跑确认。

方法卡的复跑一致不等同于独立交叉一致或 Lean 确认。

[MIT License](LICENSE)。
