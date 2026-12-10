# Paper Audit Method Kit

给 [Paper Audit Desk](https://github.com/lizaixi01/paper-audit-desk) 增加两个入口：领题前按双轨得分机会排序，开审前检索其他论文中已经机器人复跑的方法。仅依赖 Python 3.10+ 标准库。插件本身不联网、不领取、不提交、不执行论文脚本。

## 从一份官方快照开始

从论文审计台的 `data/` 保存同一批次的 tasks.json、claims.json、submissions.json、lean_queue.json 到目录 data。在本仓库根目录运行：

```text
python -m audit_kit.cli rank data --user gengmj --limit 10
python -m audit_kit.cli lean-queue data --user gengmj
python -m audit_kit.cli prompt task.json claims_entry.json
python -m audit_kit.cli validate result.json
python -m audit_kit.cli seed ../runs ../state.json
python -m audit_kit.cli writeback task.json result.json trusted-bot-comment.txt
python -m unittest discover -s tests -v
```

task.json 是 tasks 中的单条对象；claims_entry.json 是对应论文的领取信息（无则传空对象）。validate 只检查脚本 AST，非零退出表示至少一个脚本无效；仍需运行宿主的 desk.py check 和官方隔离复跑。

## 排序读法

官方总分 = Lean 分 + 线索分。倍率 b：引用数 ≥100 为 3，≥50 为 2，否则为 1。交叉一致按两人较轻一档、每篇最高一次（10 / 3 / 1 × b）；其余复跑通过 1；推荐命中实质性问题 +5。Lean 形式化 / 审核 / 单条证明分别为 5 / 2 / 1；实质性确认按篇 30 × b；证伪笔误 3；更正冻结错命题 5。[计分与证据等级](https://github.com/lizaixi01/paper-audit-desk#计分两轨)。

先剔除已领、满三位审计人、自己审过及显式排除的论文。三个梯队分别降序，平分按编号：

1. 待交叉复核：S 为前人有效 fail 的最高档分，立即线索机会 C = S × b。Lean 潜力 L =（实质性 30，否则 3）× b。优先值 100C + L + 0.01 × 引用数。
2. 未领高赏金：1000 × b × 方向权重 + 引用数。
3. 其余可领：100 × 方向权重 + 引用数。

code / seq / graph / nt / alg / other 权重分别为 1.35 / 1.30 / 1.25 / 1.20 / 1.05 / 0.90。新论文没有前人线索，其立即分为 0。Lean 队列另按实质性确认上限 30 × b 排序，以 mine 标注参与者。潜力是排程指标，不是到账预测，不能将同一论文的多条上限累加。

## 接入审计循环

将本目录作为宿主的同级源码插件（宿主根目录下的 paper-audit-method-kit），将插件根目录加入 sys.path 后导入 audit_kit：

- **领取前**：optimizer.rank_optimal_candidates 接收四份 JSON、当前账号及可选方向、排除集；原宿主继续负责已领任务、互斥、配额及 GitHub Issue 去重。
- **构造提示**：methods.retrieve_audit_methods 按方向及标题、摘要、复核标签匹配，默认取分数 ≥3 的前两张卡；format_method_hints 输出最多 900 字，排除同篇卡片，防止照搬复核答案。
- **提交前**：validator.check_non_trivial_script 复刻官方 CI 的 hollow 节点条件，并提前拒绝语法错误。它识别结构，不判定数学正确性。
- **复跑后**：仅把可信机器人评论传给 methods.writeback_verified_submission。核对论文号、回复首行、逐条结论标签、状态、严重度和复跑勾选；按论文合并，跨进程锁内原子替换。seed 从本机 meta、result 和 state 核对提交记录，不把 pending、退回或本地检查当作机器人确认。

methods/library.json 是实际历史快照：一篇一张卡，内含可复用步骤、所测范围、防误报检查和反例摘要，source 可回查原提交。复跑一致与独立交叉一致、Lean 确认是不同证据等级。卡片结构见 methods/schema.json。

MIT License。
