"""Retrieve compact case-based methods and merge only bot-verified examples."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import tempfile

LIBRARY = Path(__file__).resolve().parents[1] / "methods" / "library.json"
STOP = set("with the and for from over some using class finite theorem lemma proposition corollary equation table remark section example".split())


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def library(path=None):
    return read(path or LIBRARY)


def tokens(text):
    return {w for w in re.findall(r"[a-z][a-z0-9-]{2,}|[\u3400-\u9fff]{2,}", text.lower()) if w not in STOP}


def compact(value, n):
    text = " ".join(str(value or "").split())
    return text if len(text) <= n else text[:n-1] + "…"


# Translate observed audit operations into reusable instructions, not new findings.
ROUTINES = (
    (r"重量分布|重量枚举|weight (?:enumerator|distribution)", "由生成矩阵枚举小码的不同码字，逐个计算重量；将频数表而非仅最小重量与公式比较。"),
    (r"自相关|autocorrelation", "直接按定义逐项求小周期序列的相关值，再与闭式比较；分清周期和非周期约定。"),
    (r"同构类|对称群|群作用|轨道", "先在小实例上枚举对象，再按原文群作用分轨；分别核对原始计数与等价类数。"),
    (r"素理想|prime ideals", "从小有限环的运算表独立枚举真理想，按素性定义筛选，再与论文分类逐项比较。"),
    (r"系数|coefficient", "在最小允许阶数按定义展开，两边按同一基排序并逐系数比较，记录首个差异。"),
    (r"特征值|谱半径|eigenvalue", "从小实例直接构造矩阵，按原文重数和归一化约定核对特征多项式或谱。"),
)


def procedure(technique, boundary, counterexample):
    evidence = " ".join((technique, boundary, counterexample))
    return next((hint for pattern, hint in ROUTINES if re.search(pattern, evidence, re.I)),
                compact(boundary or technique, 160))


def verified_card(pid, task, result, feedback):
    header = f"收到 `{pid}` 的审计结果，脚本已在隔离环境复跑，全部一致。"
    if result.get("paper") != pid or not feedback or feedback.splitlines()[0].strip() != header:
        return None
    examples = []
    for c in result.get("claims", []):
        status, label, severity = (c.get(k) for k in ("status", "label", "severity"))
        if status not in ("pass", "fail") or not label or severity not in ("实质性","轻微","笔误","无"):
            continue
        prefix = f"| {label} | {status} | {severity} |"
        if not any(row.startswith(prefix) and row.rstrip().endswith("✓ |") for row in feedback.splitlines()):
            continue
        technique = compact(c.get("instances_tested") or c.get("false_positive_check"), 280)
        if technique:
            boundary = compact(c.get("false_positive_check"), 300)
            counter = compact(c.get("counterexample"), 300) if status == "fail" else ""
            examples.append(dict(label=label, status=status, severity=severity, technique=technique,
                                 procedure=procedure(technique, boundary, counter), boundary=boundary, counterexample=counter))
    if not examples:
        return None
    title = result.get("title") or task.get("title") or pid
    return dict(paper=pid, title=title, topic=task.get("topic") or "other",
                keywords=sorted(tokens(title + " " + " ".join(e["label"] for e in examples))), source=task.get("submit_url") or "",
                examples=examples)


@contextmanager
def exclusive(path):
    # OS releases this byte-range lock even after an interrupted writer.
    with path.open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def merge(cards, path=None):
    path = Path(path or LIBRARY)
    with exclusive(path.with_suffix(".lock")):
        old = library(path) if path.exists() else {"version": 1, "methods": []}
        rows = {r["paper"]: r for r in old["methods"]}
        for card in cards:
            rows[card["paper"]] = card
        new = {"version": 1, "methods": [rows[k] for k in sorted(rows)]}
        if path.exists() and new == old:
            return 0
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".tmp", mode="w", encoding="utf8") as f:
            tmp = Path(f.name)
            json.dump(new, f, ensure_ascii=False, indent=2)
            f.write("\n")
        try:
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
        return sum(c not in old["methods"] for c in cards)


def writeback_verified_submission(pid, task, result_data, bot_feedback, path=None):
    card = verified_card(pid, task, result_data, bot_feedback)
    return merge([card], path) if card else 0


def seed_from_runs(runs_dir, state_file, path=None):
    papers = read(state_file)["papers"]
    cards = []
    for folder in sorted(Path(runs_dir).glob("*/meta.json")):
        m = read(folder)
        pid = m.get("paper")
        t = papers.get(pid, {})
        if (t.get("status") != "submitted" or not m.get("submit_ok") or
                not m.get("validation_passed") or not m.get("submit_url") or m["submit_url"] != t.get("submit_url")):
            continue
        card = verified_card(pid, t, read(folder.with_name("result.json")), m.get("bot_feedback"))
        if card:
            cards.append(card)
    return merge(cards, path)


def retrieve_audit_methods(task, claims_entry, top_k=2, min_score=3.0, path=None):
    labels = claims_entry.get("check") or claims_entry.get("check_for") or []
    query = tokens(" ".join(str(task.get(k) or "") for k in ("title","abstract","why"))+" "+" ".join(labels))
    found = []
    for card in library(path)["methods"]:
        if card["paper"] == task.get("id"):  # independent review: never inject this paper's answers
            continue
        overlap = query.intersection(card["keywords"])
        score = 3*bool(task.get("topic") == card["topic"] != "other") + 2*len(overlap)
        if score >= min_score:
            examples = sorted(card["examples"], key=lambda e: (
                len(query & tokens(e["label"])), e["status"]=="fail", bool(e["boundary"])), reverse=True)
            found.append((score, {**card, "examples": examples}))
    return [c for _, c in sorted(found, key=lambda p: (-p[0], p[1]["paper"]))[:max(0, top_k)]]


def format_method_hints(matched_methods):
    sections = []
    for c in matched_methods:
        x = c["examples"][0]
        lines = [f"参照 {c['paper']}：{compact(x['procedure'], 135)}"]
        if x["boundary"] and not x["boundary"].startswith(x["procedure"].rstrip("…")):
            lines.append("误报边界："+compact(x["boundary"], 135))
        elif x["technique"]:
            lines.append("实例范围："+compact(x["technique"], 100))
        if x["counterexample"]:
            lines.append("反例要点："+compact(x["counterexample"], 115))
        sections.append("\n".join(lines))
    return compact_block(sections)


def compact_block(sections):
    return ("## 已复跑方法（按当前论文定义独立重算）\n"+"\n\n".join(sections))[:900] if sections else ""
