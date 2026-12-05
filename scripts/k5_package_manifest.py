#!/usr/bin/env python3
"""K5 denetim paketi manifesti (#367): belirli bir commit SHA'sındaki dosyaların SHA-256 değerleri.

Yol listesi tek kaynaktan okunur (varsayılan ``docs/reports/k5/package_paths.json``). İçerik çalışma
ağacından DEĞİL, ``git show <sha>:<yol>`` ile commit'ten okunur; böylece yerel değişiklikler
manifesti etkilemez. Listedeki bir yol o commit'te yoksa (veya dosya değilse) hata sayılır ve çıkış
kodu 1 olur. Yalnız standart kütüphane kullanır.

Kullanım:
    python3 -I scripts/k5_package_manifest.py --sha <SHA> [--format json|markdown]
        [--scope K5a|K5b] [--compare-to <SHA2>] [--repo <dizin>] [--paths <json>]

Çıkış kodları: 0 başarılı; 1 eksik yol; 2 kullanım/liste/SHA hatası; 3 ``--compare-to`` ile fark var.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path, PurePosixPath

DEFAULT_PATHS = "docs/reports/k5/package_paths.json"
SCOPES = ("K5a", "K5b")


class ManifestError(Exception):
    """Kullanım, liste veya SHA hatası (çıkış kodu 2)."""


def _git(repo: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, check=False)


def resolve_commit(repo: str, ref: str) -> str:
    if not ref or ref.startswith("-"):
        raise ManifestError(f"geçersiz SHA: {ref!r}")
    done = _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    if done.returncode != 0:
        raise ManifestError(f"commit çözümlenemedi: {ref!r}")
    return done.stdout.decode().strip()


def load_entries(paths_file: Path) -> list[dict]:
    try:
        doc = json.loads(paths_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ManifestError(f"yol listesi okunamadı: {paths_file}: {exc}") from exc
    entries = doc.get("kayitlar") if isinstance(doc, dict) else None
    allowed = set(doc.get("durumlar", [])) if isinstance(doc, dict) else set()
    if not isinstance(entries, list) or not entries:
        raise ManifestError("yol listesinde 'kayitlar' yok veya boş")
    seen_ids: set[str] = set()
    seen_paths: set[str] = set()
    for entry in entries:
        for key in ("id", "path", "scope", "status"):
            if key not in entry:
                raise ManifestError(f"kayıtta '{key}' alanı yok: {entry!r}")
        if entry["id"] in seen_ids:
            raise ManifestError(f"yinelenen id: {entry['id']}")
        seen_ids.add(entry["id"])
        if entry["scope"] not in SCOPES:
            raise ManifestError(f"{entry['id']}: scope K5a veya K5b olmalı")
        if allowed and entry["status"] not in allowed:
            raise ManifestError(f"{entry['id']}: bilinmeyen durum {entry['status']!r}")
        path = entry["path"]
        if path is None:
            continue
        posix = PurePosixPath(path)
        if posix.is_absolute() or ".." in posix.parts or "\\" in path or not path.strip():
            raise ManifestError(f"{entry['id']}: yol göreli ve depo içinde olmalı: {path!r}")
        if path in seen_paths:
            raise ManifestError(f"yinelenen yol: {path}")
        seen_paths.add(path)
    return entries


def blob_sha256(repo: str, commit: str, path: str) -> str | None:
    """Commit'teki dosyanın SHA-256'sı; yol yoksa veya dosya değilse None."""
    spec = f"{commit}:{path}"
    kind = _git(repo, "cat-file", "-t", spec)
    if kind.returncode != 0 or kind.stdout.decode().strip() != "blob":
        return None
    shown = _git(repo, "show", spec)
    if shown.returncode != 0:
        return None
    return hashlib.sha256(shown.stdout).hexdigest()


def build_manifest(repo: str, sha: str, entries: list[dict], scope: str | None, compare_to: str | None) -> dict:
    commit = resolve_commit(repo, sha)
    other = resolve_commit(repo, compare_to) if compare_to else None
    rows = []
    for entry in entries:
        if scope and entry["scope"] != scope:
            continue
        row = {k: entry.get(k, "") for k in ("id", "path", "scope", "status", "note")}
        if entry["path"] is None:
            row.update(sha256=None, missing=False, file=False)
        else:
            digest = blob_sha256(repo, commit, entry["path"])
            row.update(sha256=digest, missing=digest is None, file=True)
            if other:
                prev = blob_sha256(repo, other, entry["path"])
                row["compare_sha256"] = prev
                row["changed"] = prev != digest
        rows.append(row)
    return {
        "commit": commit,
        "compare_to": other,
        "scope": scope or "hepsi",
        "entries": rows,
        "missing": [r["path"] for r in rows if r["missing"]],
        "changed": [r["path"] for r in rows if r.get("changed")],
    }


def render_markdown(manifest: dict) -> str:
    commit = manifest["commit"]
    lines = [
        f"Denetim SHA'sı: `{commit}` — kapsam: {manifest['scope']}",
        "",
        f"| # | Yol | SHA-256 (`{commit[:7]}`) | Durum | Denetim |",
        "|---|---|---|---|---|",
    ]
    for r in manifest["entries"]:
        if not r["file"]:
            digest = "—"
        elif r["missing"]:
            digest = "**EKSİK**"
        else:
            digest = f"`{r['sha256']}`"
        label = f"`{r['path']}`" if r["path"] else r["note"]
        lines.append(f"| {r['id']} | {label} | {digest} | {r['status']} | {r['scope']} |")
    if manifest["missing"]:
        lines += ["", f"EKSİK yollar ({len(manifest['missing'])}): " + ", ".join(f"`{p}`" for p in manifest["missing"])]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--sha", required=True, help="manifestin hesaplanacağı commit")
    ap.add_argument("--repo", default=".", help="git deposu (varsayılan: geçerli dizin)")
    ap.add_argument("--paths", default=None, help=f"yol listesi (varsayılan: <repo>/{DEFAULT_PATHS})")
    ap.add_argument("--format", choices=("json", "markdown"), default="json")
    ap.add_argument("--scope", choices=SCOPES, default=None, help="yalnız bu denetim kapsamı")
    ap.add_argument("--compare-to", default=None, help="ikinci commit; SHA-256 farkını işaretler")
    args = ap.parse_args(argv)
    try:
        paths_file = Path(args.paths) if args.paths else Path(args.repo) / DEFAULT_PATHS
        entries = load_entries(paths_file)
        manifest = build_manifest(args.repo, args.sha, entries, args.scope, args.compare_to)
    except ManifestError as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        sys.stdout.write(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")
    else:
        sys.stdout.write(render_markdown(manifest))
    if manifest["missing"]:
        print(f"HATA: {len(manifest['missing'])} yol {manifest['commit'][:7]} içinde yok", file=sys.stderr)
        return 1
    if manifest["changed"]:
        print(f"FARK: {len(manifest['changed'])} yol iki commit arasında değişti", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
