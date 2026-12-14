import json, pathlib, sys, time
R = pathlib.Path("/home/vest/qit_k4_rehearsal/reports/r1")
A = R / "analysis"
for d in ("client", "server", "operator", "nginx"):
    (A / d).mkdir(parents=True, exist_ok=True)
with open(A / "client/requests.jsonl", "w") as fh:
    for sc in ("S0", "S1"):
        src = R / sc / ("client" if sc == "S0" else "load/client") / "requests.jsonl"
        fh.write(src.read_text())
for name in ("cgroup.jsonl", "app_events_a.jsonl", "app_events_b.jsonl"):
    (A / "server" / name).write_text((R / "S1/server" / name).read_text())
port8000_open = sys.argv[1] != "0"
ev = [{"scenario": "S0", "kind": "nginx_t_ok", "value": True, "note": "nginx -t (yerel yapılandırma) başarılı"},
      {"scenario": "S0", "kind": "port_8000_external_closed", "value": not port8000_open,
       "note": "yerel: ss -ltn'de :8000 dinleyen yok (dış ağdan ölçüm değil)"}]
(A / "operator/events.jsonl").write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in ev))
# nginx JSON günlüğü: koşu penceresindeki satırlar
(A / "nginx/access_k4.jsonl").write_text(pathlib.Path("/home/vest/qit_k4_rehearsal/nginx/logs/access_k4.jsonl").read_text())
print("ok")
