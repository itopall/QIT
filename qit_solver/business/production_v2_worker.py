"""Isolated entry point for untrusted v2 imports."""
from __future__ import annotations

import base64
import json
import sys

from qit_solver.business.production_v2 import V2Error, import_v2


def main() -> None:
    try:
        request = json.load(sys.stdin)
        files = {key: (item["name"], base64.b64decode(item["data"], validate=True))
                 for key, item in request["files"].items()}
        payload = {"ok": True, "result": import_v2(files)}
    except V2Error as exc:
        payload = {"ok": False, "status": exc.status, "code": exc.code, "issue": exc.issue}
    except MemoryError:
        payload = {"ok": False, "status": 413, "code": "IMPORT_RESOURCE_LIMIT",
                   "issue": {"file": "yükleme", "row": None, "column": None,
                             "message": "Import bellek sınırı aşıldı.", "code": "IMPORT_RESOURCE_LIMIT"}}
    except Exception:
        payload = {"ok": False, "status": 500, "code": "INTERNAL_ERROR",
                   "issue": {"file": "yükleme", "row": None, "column": None,
                             "message": "Import işçisi tamamlanamadı.", "code": "INTERNAL_ERROR"}}
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
