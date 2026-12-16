"""#367 K5: scripts/k5_package_manifest.py — commit'ten (çalışma ağacından değil) SHA-256 manifesti."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "k5_package_manifest.py"
spec = importlib.util.spec_from_file_location("k5_package_manifest", SCRIPT)
assert spec is not None and spec.loader is not None
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

REPO_PATHS = Path(__file__).resolve().parents[1] / "docs" / "reports" / "k5" / "package_paths.json"


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        capture_output=True, text=True, check=True,
    )
    return done.stdout.strip()


def write_list(repo: Path, records: list[dict]) -> Path:
    path = repo / "paths.json"
    path.write_text(json.dumps({"surum": 1, "durumlar": ["Hazır", "K3 sonrası"], "kayitlar": records}), encoding="utf-8")
    return path


def rec(i: str, path, scope="K5b", status="Hazır") -> dict:
    return {"id": i, "path": path, "scope": scope, "status": status, "note": ""}


@pytest.fixture()
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "a.txt").write_bytes(b"alpha\n")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.txt").write_bytes(b"beta\n")
    git(tmp_path, "add", "a.txt", "sub/b.txt")
    git(tmp_path, "commit", "-q", "-m", "ilk")
    return tmp_path


def test_hash_comes_from_commit_not_worktree(repo):
    first = git(repo, "rev-parse", "HEAD")
    (repo / "a.txt").write_bytes(b"degisti-ama-commitlenmedi\n")  # çalışma ağacı kirli
    entries = mod.load_entries(write_list(repo, [rec("P01", "a.txt"), rec("P02", "sub/b.txt", "K5a")]))
    manifest = mod.build_manifest(str(repo), first, entries, None, None)
    by_id = {r["id"]: r for r in manifest["entries"]}
    assert by_id["P01"]["sha256"] == hashlib.sha256(b"alpha\n").hexdigest()
    assert by_id["P02"]["sha256"] == hashlib.sha256(b"beta\n").hexdigest()
    assert manifest["commit"] == first and manifest["missing"] == []


def test_missing_path_is_error_exit_1(repo, capsys):
    plist = write_list(repo, [rec("P01", "a.txt"), rec("P02", "yok.txt")])
    code = mod.main(["--repo", str(repo), "--paths", str(plist), "--sha", "HEAD"])
    out = capsys.readouterr()
    assert code == 1
    assert json.loads(out.out)["missing"] == ["yok.txt"]
    assert "yok" in out.err or "1 yol" in out.err


def test_directory_is_not_a_file_counts_missing(repo):
    plist = write_list(repo, [rec("P01", "sub")])
    manifest = mod.build_manifest(str(repo), "HEAD", mod.load_entries(plist), None, None)
    assert manifest["missing"] == ["sub"]


def test_scope_filter_and_non_file_entries(repo):
    plist = write_list(repo, [rec("P01", "a.txt", "K5b"), rec("P02", "sub/b.txt", "K5a"), rec("P03", None, "K5a", "K3 sonrası")])
    manifest = mod.build_manifest(str(repo), "HEAD", mod.load_entries(plist), "K5a", None)
    assert [r["id"] for r in manifest["entries"]] == ["P02", "P03"]
    assert manifest["entries"][1]["sha256"] is None and manifest["entries"][1]["missing"] is False


def test_compare_to_flags_changed_and_exit_3(repo, capsys):
    first = git(repo, "rev-parse", "HEAD")
    (repo / "a.txt").write_bytes(b"alpha2\n")
    git(repo, "commit", "-q", "-am", "ikinci")
    plist = write_list(repo, [rec("P01", "a.txt"), rec("P02", "sub/b.txt")])
    code = mod.main(["--repo", str(repo), "--paths", str(plist), "--sha", "HEAD", "--compare-to", first])
    out = json.loads(capsys.readouterr().out)
    assert code == 3
    assert out["changed"] == ["a.txt"]
    same = mod.main(["--repo", str(repo), "--paths", str(plist), "--sha", "HEAD", "--compare-to", "HEAD"])
    capsys.readouterr()
    assert same == 0


def test_markdown_table(repo, capsys):
    plist = write_list(repo, [rec("P01", "a.txt"), rec("P02", None, "K5a", "K3 sonrası"), rec("P03", "yok", "K5a")])
    code = mod.main(["--repo", str(repo), "--paths", str(plist), "--sha", "HEAD", "--format", "markdown"])
    text = capsys.readouterr().out
    assert code == 1
    assert hashlib.sha256(b"alpha\n").hexdigest() in text
    assert "| P01 | `a.txt` |" in text and "**EKSİK**" in text and "| P02 |" in text


@pytest.mark.parametrize("bad", ["/etc/passwd", "../x", "a\\b", " "])
def test_unsafe_paths_rejected(repo, bad):
    with pytest.raises(mod.ManifestError):
        mod.load_entries(write_list(repo, [rec("P01", bad)]))


def test_duplicate_id_unknown_status_and_scope_rejected(repo):
    with pytest.raises(mod.ManifestError):
        mod.load_entries(write_list(repo, [rec("P01", "a.txt"), rec("P01", "sub/b.txt")]))
    with pytest.raises(mod.ManifestError):
        mod.load_entries(write_list(repo, [rec("P01", "a.txt", status="Bilinmiyor")]))
    with pytest.raises(mod.ManifestError):
        mod.load_entries(write_list(repo, [rec("P01", "a.txt", scope="K9")]))


def test_bad_sha_exit_2(repo, capsys):
    plist = write_list(repo, [rec("P01", "a.txt")])
    assert mod.main(["--repo", str(repo), "--paths", str(plist), "--sha", "0" * 40]) == 2
    assert mod.main(["--repo", str(repo), "--paths", str(plist), "--sha=--help"]) == 2
    capsys.readouterr()


def test_repo_path_list_is_valid():
    entries = mod.load_entries(REPO_PATHS)
    ids = [e["id"] for e in entries]
    assert ids[:16] == [f"P{n:02d}" for n in range(1, 17)]
    assert {e["scope"] for e in entries[:16]} == {"K5b"}
    paths = [e["path"] for e in entries]
    assert "deploy/pilot/qit-pilot@.service" in paths and "deploy/pilot/qit-pilot.service" not in paths


ROOT = Path(__file__).resolve().parents[1]
PREREG = ROOT / "docs" / "reports" / "K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md"
SERVER_REHEARSAL = "K3/K4 sunucu provası sonrası"


def test_deploy_pilot_tree_is_fully_classified():
    """N5 (#485): deploy/pilot/** altındaki her dosya listede ya da gerekçeli dışlama listesinde olmalı."""
    doc = json.loads(REPO_PATHS.read_text(encoding="utf-8"))
    listed = {e["path"] for e in doc["kayitlar"] if e["path"]}
    excluded = {e["path"]: e["neden"] for e in doc["dislananlar"]}
    assert all(reason.strip() for reason in excluded.values())
    assert not listed & set(excluded), "hem listede hem dışlamada olan yol"
    for path in excluded:
        assert path.startswith("deploy/pilot/") and (ROOT / path).is_file(), path
    tree = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "deploy" / "pilot").rglob("*") if p.is_file())
    unclassified = [p for p in tree if p not in listed and p not in excluded]
    assert unclassified == [], f"K5 paket listesinde veya dislananlar'da olmayan dosyalar: {unclassified}"


def test_option_a_statuses():
    """Seçenek A (#367 sapma notu): deploy/pilot/** dondurması sunucu provasını bekler; eskimiş etiket kalmaz."""
    doc = json.loads(REPO_PATHS.read_text(encoding="utf-8"))
    assert "K3 sonrası" not in doc["durumlar"] and "K1 kararı sonrası" not in doc["durumlar"]
    by_id = {e["id"]: e for e in doc["kayitlar"]}
    for e in doc["kayitlar"]:
        if e["path"] and e["path"].startswith("deploy/pilot/"):
            assert e["status"] == SERVER_REHEARSAL, e["id"]
    assert by_id["P34"]["status"] == "Hazır" and "DEC-0035" in by_id["P34"]["note"]


def test_preregistration_table_matches_path_list():
    """Ön kayıt §6 tablosu package_paths.json'dan üretilir; elle sapma yakalanır."""
    rows = []
    for e in json.loads(REPO_PATHS.read_text(encoding="utf-8"))["kayitlar"]:
        path_cell, note = (f"`{e['path']}`", e["note"]) if e["path"] else (e["note"], "")
        rows.append(f"| {e['id']} | {path_cell} | dondurma anında betikle hesaplanır | {e['status']} | {e['scope']} | {note} |")
    text = PREREG.read_text(encoding="utf-8")
    table = [line for line in text.splitlines() if line.startswith("| P") and "dondurma anında betikle hesaplanır" in line]
    assert table == rows
