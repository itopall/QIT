# QIT-PILOT-11B — Acceptance & Closure Evidence Report

- **Status:** **ACCEPTED / CLOSED**
- **Milestone:** QIT-PILOT-11B (Controlled Ubuntu Localhost Installation & End-to-End Validation)
- **Closure Date:** 2026-10-25
- **Baseline Commit:** [`6a8b3038e4166b3cf99d7cd625989d8048d6dcdb`](file:///home/vest/QIT) (`HEAD`, `origin/main`)
- **Target OS:** Ubuntu 22.04.5 LTS
- **Deployment Mode:** LOCALHOST ONLY

---

## 1. Executive Summary & Provenance

QIT-PILOT-11B established and verified an isolated, hardened local deployment of the QIT Solver on a single-operator Ubuntu system. The pilot execution traversed Gates 0 through 7 under controlled operator steps, followed by an independent Gate 8 acceptance and cleanup audit.

### Evidence Provenance
1. **Execution Logs (Gates 0–7):** Recorded in session `conversation://68d9976c-de51-4c4c-9ec2-ac75a0fcde7a` (`/home/vest/.gemini/antigravity-cli/brain/68d9976c-de51-4c4c-9ec2-ac75a0fcde7a/.system_generated/logs/transcript.jsonl`).
2. **Acceptance & Verification Audit (Gate 8):** Recorded in session `conversation://21e62a35-1d1f-471e-a1af-b62cb5c71264` (`/home/vest/.gemini/antigravity-cli/brain/21e62a35-1d1f-471e-a1af-b62cb5c71264/.system_generated/logs/transcript.jsonl`).
3. **Pre-Change Verification (QIT-POST-PILOT-01A):** Verified live systemd status (`enabled`), socket permissions, and complete removal of temporary staging artifacts.

---

## 2. Gate Verification Matrix (Gates 0–8 PASS)

| Gate | Scope | Verification & Evidence | Status |
|------|-------|-------------------------|:------:|
| **GATE 0** | **Baseline Integrity & System Readiness** | Exact HEAD match `6a8b3038e4166b3cf99d7cd625989d8048d6dcdb`; ports 80/443/8000 unoccupied; Mosquitto (1883/9001) untouched; mkcert local root CA intact; existing worktree preserved. | **PASS** |
| **GATE 1** | **Package Provisioning & Port Isolation** | Minimal installation of `nginx` and `apache2-utils`; no disruption to system ROS/AWMS packages; default HTTP exposure prevented. | **PASS** |
| **GATE 2** | **Isolated Application Installation** | Isolated installation at `/opt/qit` deployed from clean archive of commit `6a8b303` (SHA-256 verified; 0 traversal/symlink vulnerabilities); dedicated locked system user `qit:www-data`; isolated virtual environment `/opt/qit/.venv`. | **PASS** |
| **GATE 3** | **Configuration & Secret Provisioning** | Environment file `/etc/qit/pilot.env` (`chmod 0600`, `qit:www-data`); HTTP Basic Auth file `/etc/nginx/qit_pilot.htpasswd` (`chmod 0640`, `root:www-data`). Secrets excluded from logs and command lines. | **PASS** |
| **GATE 4** | **Systemd Service Setup & Hardening** | Unit installed at `/etc/systemd/system/qit-localhost.service`; sandboxing active (`ProtectSystem=strict`, `ProtectHome=yes`, `NoNewPrivileges=yes`, `PrivateTmp=yes`, `LimitNOFILE=65536`, `MemoryMax=2G`); UDS `/run/qit/qit.sock` (`mode 0660`, `qit:www-data`). Service actively running and **enabled** for boot persistence. | **PASS** |
| **GATE 5** | **TLS Certificate Provisioning** | Localhost SAN certificate (`localhost`, `127.0.0.1`, `::1`) signed by local root CA (`mkcert`); installed at `/etc/ssl/certs/qit-pilot.crt` (`0644`) and `/etc/ssl/private/qit-pilot.key` (`0600`). Modulus matched, system trust store verified (`OK`), zero browser security exceptions. | **PASS** |
| **GATE 6** | **Nginx Localhost Reverse Proxy** | Configuration `/etc/nginx/sites-enabled/qit-localhost.conf` strictly restricted to `127.0.0.1` and `[::1]` on ports 80 (HTTP) and 443 (HTTPS/HTTP2); no external interfaces bound; proxy pass to `/run/qit/qit.sock`. | **PASS** |
| **GATE 7** | **End-to-End Live Validation** | Live verification of HTTP $\to$ HTTPS 301 redirect; Basic Auth unauthorized 401 and authorized 200; TCP 8000 closed; workforce optimization solve executed through HTTPS endpoint solving 4/4 tasks to exact canonical optimum 1625 TL with zero capacity violations. | **PASS** |
| **GATE 8** | **Final Acceptance & Staging Cleanup** | System status re-verified; `/home/vest/.qit-tls-staging` and `/home/vest/qit_clean_6a8b303.tar` removed from disk; service enabled; clean rollback plan documented. | **PASS** |

---

## 3. Operational Architecture & Isolation Verification

### 3.1 Backend Service & IPC
- **Service Unit:** `/etc/systemd/system/qit-localhost.service`
- **Enablement & Active State:** `enabled`; `Active: active (running)` under PID 1340614.
- **Process Invocation:** `/opt/qit/.venv/bin/python -m qit_solver web --uds /run/qit/qit.sock --uds-perms 0660`
- **Socket Permissions:** `/run/qit/qit.sock` owned by `qit:www-data`, permission `0660`.
- **Port Isolation:** TCP port 8000 is not bound; direct unauthorized TCP bypass is structurally prevented.

### 3.2 Web Boundary & TLS Security
- **Reverse Proxy:** Nginx 1.18.0 listening exclusively on loopback:
  - `127.0.0.1:80` and `[::1]:80` $\to$ `301 Moved Permanently` to `https://$host$request_uri`
  - `127.0.0.1:443 ssl http2` and `[::1]:443 ssl http2`
- **TLS Profile:** SAN includes `DNS:localhost`, `IP:127.0.0.1`, `IP:::1`. Zero certificate validation warnings in local browsers.
- **Access Control:** HTTP Basic Auth active on all non-static routes via `/etc/nginx/qit_pilot.htpasswd`.

### 3.3 Test Suite & Optimization Validation
- **Profile Test Suite:** [`tests/test_sec03_localhost_profile.py`](file:///home/vest/QIT/tests/test_sec03_localhost_profile.py) passed **48/48 PASS** covering socket permissions, loopback-only binding assertions, security sandbox constraints, and request limits.
- **Live Workforce Optimization:** Executed via `POST /v1/solve` on `https://localhost/v1/solve`:
  - 4/4 jobs scheduled.
  - Objective: **1625 TL** (exact verified canonical baseline match; ground truth confirmed via [`tests/test_business_workforce.py`](file:///home/vest/QIT/tests/test_business_workforce.py)).
  - Zero resource or worker capacity violations.

---

## 4. Cleanup & Staging State

- Temporary TLS staging directory (`/home/vest/.qit-tls-staging`): **CONFIRMED REMOVED**
- Temporary deployment archive (`/home/vest/qit_clean_6a8b303.tar`): **CONFIRMED REMOVED**
- No temporary build files or unencrypted credential artifacts remain in user home directories.

---

## 5. Remaining Limitations & Boundaries

1. **No Real OS Reboot Test:**
   While `qit-localhost.service` is verified as `enabled` (`systemctl is-enabled` returns `enabled`), a live machine reboot has not been performed to verify automatic cold-boot recovery.
2. **Single-Operator / Localhost Bound:**
   The installation is strictly confined to `127.0.0.1` and `::1`. It does not support multi-user concurrent sessions, LAN access, or external deployment.
3. **No Demonstrated Quantum Advantage:**
   All optimization solves were performed using classical solvers (`exact_reference` / `classical_heuristic`). Quantum simulation features (`quantum_local`) remain experimental prototypes with no claim of quantum advantage.
