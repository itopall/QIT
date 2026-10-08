# Task 23 — clean installation and local start

## Environment and procedure

- Starting repository `main` HEAD, `origin/main`, and remote `main`: `a933ad9f8fc84740007de8884a1abf1dccb838e9`; clean tree at start.
- Linux, Python 3.10.12. Created `/tmp/qit-task23-venv` with `python3 -m venv`; installed `requirements.txt` using that environment's pip. No system packages were changed.
- `env -u PYTHONPATH /tmp/qit-task23-venv/bin/python -m pip check`: `No broken requirements found.` The host's inherited `PYTHONPATH` contains unrelated ROS distributions with missing dependencies; removing that inherited path is necessary to audit the isolated QIT installation accurately.
- Started `python scripts/start_local.py --port 8765` using the venv interpreter. One Uvicorn PID, loopback bind; no worker processes. `GET /health` returned HTTP 200 `{"status":"ok","service":"qit-solver"}` and `GET /` returned HTTP 200. First workforce optimization in Chrome returned HTTP 200 and independently validated objective 1625; see [browser evidence](task23_browser_evidence.json).

## Startup and shutdown cases

| Case | Result | Observation |
| --- | --- | --- |
| Single worker, configurable port, localhost default | PASS | `scripts/start_local.py --port 8765`; Uvicorn PID 238808; `127.0.0.1:8765` |
| Missing dependencies | PASS | Empty venv exited 2 with Turkish dependency list and `pip install -r requirements.txt` guidance |
| Port occupied | PASS | Second start on 8765 exited 2 with Turkish address/port error and alternate port advice |
| Ctrl+C cleanup | PASS | Supervised error/recovery run sent SIGINT to each server; exit completed, no server or solver child remained on port 8768 |
| Health, web, first solve | PASS | HTTP 200, 200, 200 respectively; Chrome displayed `VALID` |

README now gives the isolated installation and supported single-worker launcher. The shell's ROS `PYTHONPATH` is an environment-specific audit caveat, not a QIT dependency failure.
