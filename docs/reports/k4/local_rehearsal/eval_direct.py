"""Ön prova: S0 kapısını atlayarak tek senaryo değerlendiricisini çağırır (yalnız tanı; hüküm değil)."""
import json, pathlib, sys
sys.path.insert(0, "/home/vest/QIT-worktrees/372-local-k4-rehearsal")
import scripts.analyze_k4 as ak
A = pathlib.Path(sys.argv[1]); sc = sys.argv[2]
th = json.loads(pathlib.Path("/home/vest/QIT-worktrees/372-local-k4-rehearsal/docs/reports/k4/thresholds.draft.json").read_text())
client = ak.read_jsonl(A / "client/requests.jsonl"); samples = ak.read_jsonl(A / "server/cgroup.jsonl")
events = ak.read_jsonl(A / "operator/events.jsonl"); nginx = ak.read_jsonl(A / "nginx/access_k4.jsonl")
app = ak.read_app_events(A / "server")
recs = [r for r in client if r.get("scenario") == sc]
checks = ak.EVALUATORS[sc](recs, samples, events, nginx, th, {"app_solves": ak.index_app_solves(app)})
print(sc, ak.fold(checks))
for c in checks:
    print(" ", json.dumps(c, ensure_ascii=False)[:320])
