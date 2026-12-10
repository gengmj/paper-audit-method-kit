"""Deterministic paper and Lean queues. Scores are conditional, not earned."""
from collections import defaultdict

SEVERITY = {"实质性": 10, "轻微": 3, "笔误": 1}
WEIGHTS = {"code": 1.35, "seq": 1.30, "graph": 1.25, "nt": 1.20, "alg": 1.05}
LEAN = {"formalize": 5, "review": 2, "prove": 1, "substantive": 30, "typo": 3, "correct": 5}
RERUN, RECOMMEND = 1, 5


def bounty(citations):
    return 3 if citations >= 100 else 2 if citations >= 50 else 1


def rank_lean_queue(lean_queue, tasks, user=None):
    catalog = {t["id"]: t for t in tasks}
    rows = []
    for entry in lean_queue:
        if entry.get("lean", {}).get("status", "queued") != "queued":
            continue
        t = catalog.get(entry["paper"], {})
        b = bounty(int(t.get("citations") or 0))
        rows.append({**entry, "bounty": b, "lean_potential": 30*b,
                     "mine": bool(user and user.casefold() in {u.casefold() for u in entry.get("users", [])})})
    return sorted(rows, key=lambda r: (-r["lean_potential"], r["paper"], r["label"]))


def rank_optimal_candidates(tasks, claims, submissions, lean_queue, user, topic=None, excluded=None):
    fails = defaultdict(dict)
    for s in submissions:
        if s.get("status") == "rejected" or s.get("rerun_ok") is False:
            continue
        for c in s.get("claims", []):
            sev = c.get("severity")
            if c.get("status") == "fail" and sev in SEVERITY and c.get("agrees") is not False:
                prior = fails[s["paper"]]
                label = c["label"]
                if SEVERITY[sev] > SEVERITY.get(prior.get(label), 0):
                    prior[label] = sev
    queued = {e["paper"] for e in lean_queue if e.get("lean", {}).get("status", "queued") == "queued"}
    rows = []
    for t in tasks:
        pid = t["id"]
        c = claims.get(pid, {})
        auditors = {u.casefold() for u in c.get("auditors", [])}
        if (excluded and pid in excluded or topic and t.get("topic") != topic or
                user.casefold() in auditors or len(auditors) >= 3 or c and c.get("status") != "check"):
            continue
        cites = int(t.get("citations") or 0)
        b, w = bounty(cites), WEIGHTS.get(t.get("topic"), .90)
        prior = fails[pid] if c else {}
        sev = max(prior.values(), key=SEVERITY.get, default=None)
        clue = SEVERITY.get(sev, 0)*b
        if c:
            tier, lean = 1, (30 if sev == "实质性" else 3)*b
            priority = clue*100 + lean + cites*.01
        else:
            tier, lean = (2 if b >= 2 else 3), 30*b
            priority = b*1000*w+cites if tier == 2 else w*100+cites
        reason = ("交叉复核", "高赏金新论文", "常规新论文")[tier-1]
        rows.append({**t, "tier": tier, "priority_score": priority, "prior_max_sev": sev,
                     "prior_fail_count": len(prior), "bounty": b, "immediate_clue_score": clue,
                     "lean_potential": lean, "in_lean_queue": pid in queued,
                     "expected_clue_max": 10*b, "expected_lean_max": 30*b,
                     "reason": f"{reason} · 引用 {cites} · 赏金 ×{b}"})
    return sorted(rows, key=lambda r: (r["tier"], -r["priority_score"], r["id"]))
