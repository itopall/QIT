"""Command-line interface for QIT Solver."""

from __future__ import annotations

import argparse
import json
import os
import sys

from qit_solver.constants import (
    AUTO_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    COMPARE_MODE,
    DEFAULT_EXACT_SAFETY_GUARD,
    DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
    EXACT_REFERENCE_SOLVER_ID,
    SUPPORTED_SOLVER_IDS,
)
from qit_solver.exceptions import QITSolverError
from qit_solver.model import load_problem_from_file
from qit_solver.intake import intake, solve_intake, IntakeError
from qit_solver.service import solve, solve_competition
from qit_solver.draft import DeterministicProblemInterpreter
from qit_solver.llm_interpreter import LLMProblemInterpreter, InterpretationFailure
from qit_solver.business.p2a_ingestion import P2AIngestionError
from qit_solver.business.p2a_workflow import load_p2a_source_from_path, solve_p2a_business
from qit_solver.version import __version__


def _is_loopback(host: str) -> bool:
    import ipaddress
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python3 -m qit_solver",
        description="QIT Solver - Resource Allocation and Parallel Machine Scheduling",
    )
    parser.add_argument("--version", action="version", version=f"QIT Solver {__version__}")
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    solve_parser = subparsers.add_parser("solve", help="Solve a supported problem JSON")
    solve_parser.add_argument("problem_file", help="Path to problem JSON file")
    solve_parser.add_argument(
        "--solver",
        default=AUTO_SOLVER_ID,
        choices=list(SUPPORTED_SOLVER_IDS),
        help=f"Solver engine ID or mode (default: {AUTO_SOLVER_ID})",
    )
    solve_parser.add_argument(
        "--threshold",
        type=int,
        default=DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
        help=f"Search-space size threshold for automatic selection (default: {DEFAULT_EXACT_SEARCH_SPACE_LIMIT})",
    )
    solve_parser.add_argument(
        "--safety-guard",
        type=int,
        default=DEFAULT_EXACT_SAFETY_GUARD,
        help=f"Exact solver safety guard limit (default: {DEFAULT_EXACT_SAFETY_GUARD})",
    )
    solve_parser.add_argument(
        "--allow-unsafe-exact",
        action="store_true",
        help="Explicitly permit exact reference solver execution even when safety guard is exceeded",
    )
    solve_parser.add_argument(
        "--include-quantum",
        action="store_true",
        help="Include quantum_local candidate in comparison mode",
    )
    solve_parser.add_argument("--quantum-strategy", choices=("fixed", "parameter_search"), default="parameter_search")
    solve_parser.add_argument("--quantum-shots", type=int, default=1024)
    solve_parser.add_argument("--quantum-seed", type=int, default=20261005)
    solve_parser.add_argument("--gamma-grid", type=float, nargs="+", default=None)
    solve_parser.add_argument("--beta-grid", type=float, nargs="+", default=None)
    solve_parser.add_argument("--max-parameter-evaluations", type=int, default=16)
    solve_parser.add_argument("--max-total-shots", type=int, default=16384)
    solve_parser.add_argument("--cp-sat-time-limit", type=float, default=None, help="CP-SAT time limit in seconds")
    solve_parser.add_argument("--cp-sat-workers", type=int, default=None, help="CP-SAT worker thread count")
    solve_parser.add_argument("--cp-sat-seed", type=int, default=None, help="CP-SAT random seed")
    solve_parser.add_argument("--objective", default=None, help="Explicit scheduling objective (e.g. makespan, min_total_tardiness, min_weighted_tardiness, min_tardy_jobs)")

    model_parser = subparsers.add_parser("model", help="Classify and construct a canonical problem without solving")
    model_parser.add_argument("problem_file")
    model_parser.add_argument("--strict", action="store_true")
    intake_parser = subparsers.add_parser("solve-intake", help="Model structured input and solve it")
    intake_parser.add_argument("problem_file")
    intake_parser.add_argument("--strict", action="store_true")
    intake_parser.add_argument("--solver", choices=list(SUPPORTED_SOLVER_IDS), default=AUTO_SOLVER_ID)
    interpret_parser = subparsers.add_parser("interpret", help="Create an inspectable draft without solving")
    interpret_parser.add_argument("request_file", help="JSON object with text and optional data")
    interpret_parser.add_argument("--interpreter", choices=("deterministic", "llm"), default="deterministic")
    interpret_parser.add_argument("--provider", help="Explicit configured LLM provider")

    biz_parser = subparsers.add_parser(
        "solve-business",
        aliases=["business-solve"],
        help="Solve a business resource allocation problem from CSV bundle, XLSX, JSON or ZIP",
    )
    biz_parser.add_argument(
        "input_path",
        nargs="?",
        help="Path to business data file (.xlsx, .json, .zip) or directory of CSV files",
    )
    biz_parser.add_argument("--resources", help="Path to resources.csv")
    biz_parser.add_argument("--tasks", help="Path to tasks.csv")
    biz_parser.add_argument("--costs", help="Path to costs.csv")
    biz_parser.add_argument("--metadata", help="Optional path to metadata.csv")
    biz_parser.add_argument(
        "--solver",
        default=AUTO_SOLVER_ID,
        choices=list(SUPPORTED_SOLVER_IDS),
        help=f"Solver engine ID or mode (default: {AUTO_SOLVER_ID})",
    )
    biz_parser.add_argument("--cp-sat-time-limit", type=float, default=None, help="CP-SAT time limit in seconds")
    biz_parser.add_argument("--cp-sat-workers", type=int, default=None, help="CP-SAT worker thread count")
    biz_parser.add_argument("--cp-sat-seed", type=int, default=None, help="CP-SAT random seed")
    biz_parser.add_argument("--json", action="store_true", help="Output result as JSON (default behavior)")

    web_parser = subparsers.add_parser("web", help="Run the local web application")
    web_parser.add_argument("--version", action="version", version=f"QIT Solver {__version__}")
    web_parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    web_parser.add_argument("--port", type=int, default=8000, help="Port (default: 8000)")
    web_parser.add_argument("--uds", default=None,
                            help="Bind to a UNIX domain socket path instead of TCP host:port (localhost pilot profile)")
    web_parser.add_argument("--uds-perms", default="0660",
                            help="Octal permissions for UNIX domain socket (default: 0660; rejects world-writable permissions)")
    web_parser.add_argument("--allow-non-loopback", action="store_true",
                            help="Allow binding a non-loopback address, e.g. inside a port-forwarded container "
                                 "(no authentication; /v1 still requires a loopback Host header)")

    args = parser.parse_args(argv)

    if args.command == "web":
        import uvicorn
        import socket
        if args.uds:
            uds_path = os.path.abspath(args.uds)
            parent_dir = os.path.dirname(uds_path)
            if not os.path.isdir(parent_dir):
                print(f"QIT başlatılamadı: Soket dizini mevcut değil: {parent_dir}", file=sys.stderr)
                return 2

            try:
                perms = int(args.uds_perms, 8)
            except ValueError:
                print(f"QIT başlatılamadı: Geçersiz soket izinleri: {args.uds_perms}", file=sys.stderr)
                return 2

            if perms & 0o002:
                print(f"QIT başlatılamadı: Güvensiz soket izinleri ({args.uds_perms}). "
                      "Diğer kullanıcıların yazma iznine (world-writable) izin verilmez.", file=sys.stderr)
                return 2

            if os.path.exists(uds_path):
                test_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                try:
                    test_sock.connect(uds_path)
                    test_sock.close()
                    print(f"QIT başlatılamadı: {uds_path} soketi kullanımda.", file=sys.stderr)
                    return 2
                except OSError:
                    try:
                        os.unlink(uds_path)
                    except OSError as exc:
                        print(f"QIT başlatılamadı: Eski soket {uds_path} silinemedi ({exc.strerror}).", file=sys.stderr)
                        return 2

            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            old_umask = os.umask(0o027)
            try:
                sock.bind(uds_path)
                os.chmod(uds_path, perms)
                sock.listen(2048)
            except OSError as exc:
                print(f"QIT başlatılamadı: {uds_path} soketine bağlanılamadı ({exc.strerror}).", file=sys.stderr)
                return 2
            finally:
                os.umask(old_umask)

            print(f"QIT running on unix socket {uds_path} (mode: {oct(perms)})", flush=True)
            try:
                uvicorn.run("qit_solver.api:app", fd=sock.fileno(), workers=1)
            finally:
                try:
                    sock.close()
                except Exception:
                    pass
                if os.path.exists(uds_path):
                    try:
                        os.unlink(uds_path)
                    except OSError:
                        pass
            return 0
        if not _is_loopback(args.host) and not args.allow_non_loopback:
            print(f"QIT başlatılamadı: {args.host} loopback adresi değil. Web arayüzünde kimlik doğrulaması yoktur; "
                  "yalnızca 127.0.0.1, ::1 veya localhost kullanın (bilinçli olarak açmak için --allow-non-loopback).",
                  file=sys.stderr)
            return 2
        if not _is_loopback(args.host):
            print(f"UYARI: QIT {args.host} üzerinde kimlik doğrulaması olmadan dinleyecek. /v1 API yalnızca "
                  "127.0.0.1, localhost veya [::1] Host başlığıyla gelen istekleri kabul eder.", file=sys.stderr)
        try:
            with socket.socket() as check:
                check.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                check.bind((args.host, args.port))
        except OSError as exc:
            print(f"QIT başlatılamadı: {args.host}:{args.port} adresi kullanılamıyor ({exc.strerror}). Başka bir yerel port seçin.", file=sys.stderr)
            return 2
        print(f"QIT running at http://{args.host}:{args.port}", flush=True)
        uvicorn.run("qit_solver.api:app", host=args.host, port=args.port, workers=1)
        return 0

    if args.command not in ("solve", "model", "solve-intake", "interpret", "solve-business", "business-solve"):
        parser.print_help(sys.stderr)
        return 1

    try:
        if args.command in ("solve-business", "business-solve"):
            has_explicit_csv = bool(args.resources or args.tasks or args.costs)
            if args.input_path and has_explicit_csv:
                print("Hata: Hem input_path hem de açık CSV bayrakları (--resources, --tasks, --costs) birlikte belirtilemez.", file=sys.stderr)
                return 1
            if not args.input_path and not has_explicit_csv:
                print("Hata: Bir girdi yolu (dosya/dizin) veya --resources, --tasks, --costs bayrakları belirtilmelidir.", file=sys.stderr)
                return 1

            if has_explicit_csv:
                if not (args.resources and args.tasks and args.costs):
                    print("Hata: Açık CSV girişi için --resources, --tasks ve --costs bayraklarının tümü zorunludur.", file=sys.stderr)
                    return 1
                from pathlib import Path
                bundle: dict[str, tuple[str, bytes]] = {}
                for key, flag_val in [("resources", args.resources), ("tasks", args.tasks), ("costs", args.costs)]:
                    p = Path(flag_val)
                    if not p.exists():
                        print(f"Hata: {key} dosyası bulunamadı: {p}", file=sys.stderr)
                        return 2
                    bundle[key] = (p.name, p.read_bytes())
                if args.metadata:
                    mp = Path(args.metadata)
                    if not mp.exists():
                        print(f"Hata: metadata dosyası bulunamadı: {mp}", file=sys.stderr)
                        return 2
                    bundle["metadata"] = (mp.name, mp.read_bytes())
                source = bundle
            else:
                source = load_p2a_source_from_path(args.input_path)

            cp_sat_config = {}
            if args.cp_sat_time_limit is not None:
                cp_sat_config["time_limit"] = args.cp_sat_time_limit
            if args.cp_sat_workers is not None:
                cp_sat_config["num_workers"] = args.cp_sat_workers
            if args.cp_sat_seed is not None:
                cp_sat_config["random_seed"] = args.cp_sat_seed
            if not cp_sat_config:
                cp_sat_config = None

            result = solve_p2a_business(
                source,
                solver_id=args.solver,
                cp_sat_config=cp_sat_config,
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0

        if args.command == "interpret":
            with open(args.request_file, encoding="utf-8") as stream:
                request = json.load(stream)
            if not isinstance(request, dict) or set(request) - {"text", "data"}:
                raise ValueError("Expected object with text and optional data")
            if args.interpreter == "deterministic":
                if args.provider:
                    raise ValueError("--provider requires --interpreter llm")
                draft = DeterministicProblemInterpreter().interpret(request.get("text"), request.get("data"))
            else:
                if not args.provider:
                    raise InterpretationFailure("INTERPRETER_UNAVAILABLE", "An available provider must be selected")
                draft = LLMProblemInterpreter(args.provider).interpret(request.get("text"), request.get("data"))
            print(json.dumps(draft.to_dict(), indent=2, allow_nan=False))
            return 0
        if args.command in ("model", "solve-intake"):
            with open(args.problem_file, encoding="utf-8") as stream:
                data = json.load(stream)
            modeled = intake(data, strict=args.strict)
            if args.command == "model":
                print(json.dumps(modeled.to_dict(), indent=2, allow_nan=False))
                return 0 if modeled.status == "READY" else 2
            if modeled.status != "READY":
                print(json.dumps(modeled.to_dict(), indent=2, allow_nan=False))
                return 2
            result = solve_intake(data, strict=args.strict, solver_id=args.solver)
            print(json.dumps(result.to_dict(), indent=2))
            return 0
        problem = load_problem_from_file(args.problem_file)
        quantum_config = {
            "quantum_strategy": args.quantum_strategy, "shots": args.quantum_shots,
            "seed": args.quantum_seed, "max_parameter_evaluations": args.max_parameter_evaluations,
            "max_total_shots": args.max_total_shots,
        }
        if args.gamma_grid is not None:
            quantum_config["gamma_grid"] = args.gamma_grid
        if args.beta_grid is not None:
            quantum_config["beta_grid"] = args.beta_grid

        cp_sat_config = {}
        if getattr(args, "objective", None) is not None:
            cp_sat_config["objective"] = args.objective
        if args.cp_sat_time_limit is not None:
            cp_sat_config["time_limit"] = args.cp_sat_time_limit
        if args.cp_sat_workers is not None:
            cp_sat_config["num_workers"] = args.cp_sat_workers
        if args.cp_sat_seed is not None:
            cp_sat_config["random_seed"] = args.cp_sat_seed
        if not cp_sat_config:
            cp_sat_config = None

        if args.solver == COMPARE_MODE:
            # Produce full competition result JSON
            comp_res = solve_competition(
                problem,
                requested_mode=COMPARE_MODE,
                threshold=args.threshold,
                safety_guard=args.safety_guard,
                allow_unsafe_exact=args.allow_unsafe_exact,
                include_quantum=args.include_quantum,
                quantum_config=quantum_config,
                cp_sat_config=cp_sat_config,
            )
            print(json.dumps(comp_res.to_dict(), indent=2))
            if comp_res.winner_solver is None:
                return 2
            return 0
        else:
            result = solve(
                problem,
                solver_id=args.solver,
                threshold=args.threshold,
                safety_guard=args.safety_guard,
                allow_unsafe_exact=args.allow_unsafe_exact,
                include_quantum=args.include_quantum,
                quantum_config=quantum_config,
                cp_sat_config=cp_sat_config,
            )
            # Emit structured JSON to stdout
            print(json.dumps(result.to_dict(), indent=2))
            return 0

    except P2AIngestionError as exc:
        issue = exc.issue
        loc_parts = []
        if issue.get("file"):
            loc_parts.append(f"dosya: {issue['file']}")
        if issue.get("sheet"):
            loc_parts.append(f"sayfa: {issue['sheet']}")
        if issue.get("row") is not None:
            loc_parts.append(f"satır: {issue['row']}")
        if issue.get("column") is not None or issue.get("cell") is not None:
            col_or_cell = issue.get("cell") or issue.get("column")
            loc_parts.append(f"hücre: {col_or_cell}")
        if issue.get("field"):
            loc_parts.append(f"alan: {issue['field']}")
        if issue.get("value_preview"):
            loc_parts.append(f"değer: {issue['value_preview']!r}")
        loc_str = f" ({', '.join(loc_parts)})" if loc_parts else ""
        msg = issue.get("message") or str(exc)
        print(f"Hata [{exc.code}]: {msg}{loc_str}", file=sys.stderr)
        return 2
    except InterpretationFailure as exc:
        print(f"Error [{exc.code}]: {exc}", file=sys.stderr)
        return 2
    except QITSolverError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
