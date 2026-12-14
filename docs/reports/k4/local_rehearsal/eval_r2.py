"""Ön prova R2: tek senaryoyu S0 kapısını atlayarak değerlendirir (yalnız tanı; hüküm değil).
Kullanım: eval_r2.py <çıktı_dizini> <senaryo>  (dizin: load/client/requests.jsonl, server/, operator/)"""
import json, pathlib, sys
sys.path.insert(0, "/home/vest/qit_k4_rehearsal/releases/N-8b8a5cf881a8")
import scripts.analyze_k4 as ak
D = pathlib.Path(sys.argv[1]); sc = sys.argv[2]
th = json.loads(pathlib.Path("/home/vest/qit_k4_rehearsal/releases/N-8b8a5cf881a8/docs/reports/k4/thresholds.draft.json").read_text())
client = ak.read_jsonl(D / "load/client/requests.jsonl"); samples = ak.read_jsonl(D / "server/cgroup.jsonl")
ev = D / "operator/events.jsonl"; events = ak.read_jsonl(ev) if ev.is_file() else []
app = ak.read_app_events(D / "server")
recs = [r for r in client if r.get("scenario") == sc]
checks = ak.EVALUATORS[sc](recs, samples, events, None, th, {"app_solves": ak.index_app_solves(app)})
print(sc, ak.fold(checks), "kayıt", len(recs))
for c in checks:
    print(" ", c["verdict"], c["check"], json.dumps(c.get("detail"), ensure_ascii=False)[:220])
