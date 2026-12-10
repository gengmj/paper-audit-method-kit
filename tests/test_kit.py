import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from audit_kit import cli, methods, optimizer, validator


class Scheduling(unittest.TestCase):
    def test_boundaries_and_tiers(self):
        tasks = [dict(id=str(i), citations=n, topic="code") for i,n in enumerate([100,49,50,99,0,9000,100])]
        claims = {"0": {"status":"check","auditors":["a"]}, "4":{"status":"check","auditors":["ME"]},
                  "5":{"status":"check","auditors":["a","b","c"]},"6":{"status":"claimed"}}
        s = [{"paper":"0","claims":[{"status":"fail","label":"T","severity":"轻微"},
                                     {"status":"fail","label":"U","severity":"实质性"}]},
             {"paper":"0","status":"rejected","claims":[{"status":"fail","label":"V","severity":"笔误"}]}]
        rank = optimizer.rank_optimal_candidates
        rows = rank(tasks,claims,s,[],"me")
        self.assertEqual([r["id"] for r in rows],["0","3","2","1"])
        self.assertEqual([r["bounty"] for r in rows],[3,2,2,1])
        self.assertEqual([rows[0][k] for k in ("prior_fail_count","immediate_clue_score","lean_potential","priority_score")],
                         [2,30,90,3091])
        self.assertEqual([r["id"] for r in rank(tasks,claims,s,[],"me","code",{"0","1"})],["3","2"])
        self.assertEqual(rank(tasks,claims,s,[],"me","alg"),[])

    def test_prior_severity_beats_citations(self):
        tasks = [dict(id=p,citations=n) for p,n in zip("ab",[101,50])]
        claims = {p:{"status":"check"} for p in "ab"}
        subs = [dict(paper=p,claims=[dict(status="fail",label="x",severity=s)]) for p,s in zip("ab",["笔误","实质性"])]
        self.assertEqual([r["id"] for r in optimizer.rank_optimal_candidates(tasks,claims,subs,[],"me")],["b","a"])

    def test_lean(self):
        tasks = [dict(id=p,citations=n) for p,n in zip("abc",[100,50,0])]
        q = [dict(paper=p,label="T",users=["ME"] if p=="c" else [],lean={"status":"queued"}) for p in "cba"]
        rows = optimizer.rank_lean_queue(q+[{**q[0],"lean":{"status":"done"}}],tasks,"me")
        self.assertEqual([(r["paper"],r["lean_potential"],r["mine"]) for r in rows],
                         [("a",90,False),("b",60,False),("c",30,True)])


class Scripts(unittest.TestCase):
    def test_ci_parity(self):
        for s in ["",None,"print('CHECK pass ok')","x=","'doc'\nprint(9)"]:
            self.assertFalse(validator.check_non_trivial_script(s))
        for s in ["a=1","print(1+2)","print(sum(range(4)))","print([i for i in range(3)])"]:
            self.assertTrue(validator.check_non_trivial_script(s))


class Cards(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.lib=self.root/"library.json"
        self.task=dict(id="A",topic="code",submit_url="issue/1")
        self.res=dict(paper="A",title="Binary BCH codes",claims=[dict(label="T",status="fail",severity="轻微",
                      instances_tested="逐个枚举小码的码字重量",false_positive_check="排除重复码字",counterexample="重量为 2")])
        self.fb="收到 `A` 的审计结果，脚本已在隔离环境复跑，全部一致。\n| T | fail | 轻微 | CHECK fail example | ✓ |"
        self.write=lambda f: methods.writeback_verified_submission("A",self.task,self.res,f,self.lib)

    def test_evidence_gate(self):
        for bad in ["dry-run","退回\n"+self.fb,self.fb.replace("`A`","`B`"),self.fb.replace("✓","✗")]:
            self.assertEqual(self.write(bad),0)
        self.assertFalse(self.lib.exists())
        self.assertEqual(self.write(self.fb),1)
        self.assertEqual(self.write(self.fb),0)

    def test_two_routes_and_noise(self):
        self.write(self.fb)
        find=lambda t,c={}:methods.retrieve_audit_methods(t,c,path=self.lib)
        for t,c in [({"topic":"code"},{}),({"abstract":"binary BCH"},{}),({},{"check":["Binary BCH lemma"]})]:
            self.assertEqual(len(find(t,c)),1)
        self.assertFalse(find({"topic":"nt","title":"no overlap"}))
        self.assertFalse(find(self.task))
        hint=methods.format_method_hints(find({"topic":"code"})*5)
        self.assertLessEqual(len(hint),900)
        self.assertIn("重量为 2",hint)
        self.assertEqual(methods.format_method_hints([]),"")

    def test_seed_and_cli(self):
        folder=self.root/"runs"/"A";folder.mkdir(parents=True)
        def put(path,data):
            path.write_text(json.dumps(data),encoding="utf8")
        put(folder/"meta.json",dict(paper="A",submit_ok=True,validation_passed=True,submit_url="issue/1",bot_feedback=self.fb))
        put(folder/"result.json",self.res)
        state=self.root/"state.json"
        put(state,{"papers":{"A":{**self.task,"status":"submitted"}}})
        with patch.object(methods,"LIBRARY",self.lib), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["seed",str(folder.parent),str(state)]),0)
            self.assertEqual(methods.library()["methods"][0]["source"],"issue/1")
            self.assertEqual(cli.main(["validate",str(folder/"result.json")]),1)
        put(state,{"papers":{"A":{**self.task,"status":"submit_rejected"}}})
        self.assertEqual(methods.seed_from_runs(folder.parent,state,self.lib),0)

    def test_competing_writers(self):
        def save(i):
            pid=str(i)
            return methods.writeback_verified_submission(pid,self.task,{**self.res,"paper":pid},
                                                         self.fb.replace("`A`",f"`{pid}`"),self.lib)
        with ThreadPoolExecutor(3) as pool:
            self.assertEqual(sum(pool.map(save,range(8))),8)
        self.assertEqual(len(methods.library(self.lib)["methods"]),8)

    def test_shipped_seed(self):
        cards=methods.library()["methods"]
        self.assertTrue(cards)
        self.assertEqual(len(cards),len({c["paper"] for c in cards}))
        self.assertTrue(all(c["examples"] and c["source"].startswith("https://github.com/") for c in cards))
        self.assertTrue(any(e["counterexample"] for c in cards for e in c["examples"]))


if __name__ == "__main__":
    unittest.main()
