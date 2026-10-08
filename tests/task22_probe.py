"""Bounded Task 22 loopback and disposable cgroup experiment."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import platform
import signal
import subprocess
import sys
import time

import task21_load as t21


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'reports/task22_multiworker_results.json'


def now():
    return {'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'epoch_ns': time.time_ns()}


def proc(pid):
    path = Path(f'/proc/{pid}')
    try:
        stat = (path / 'stat').read_text().split()
        return {'pid': pid, 'ppid': int(stat[3]), 'state': stat[2], 'pgid': int(stat[4]),
                'start_ticks': int(stat[21]), 'cmdline': (path / 'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace').strip(),
                'rss_kib': t21.rss_kib(pid), 'rlimit_as_bytes': t21.address_limit_bytes(pid)}
    except FileNotFoundError:
        return {'pid': pid, 'state': 'gone'}


def request(base):
    return t21.request(base)


def multiworker():
    t21.TIMEOUT = 8.0
    attempts = []
    with t21.server(workers=2) as (base, mode, release, markers, parent):
        parent_snapshot = proc(parent.pid)
        parent_children = [proc(p) for p in t21.direct_children(parent.pid)]
        workers = [p for p in parent_children if 'multiprocessing.spawn' in p['cmdline']]
        for attempt in range(1, 9):
            release.unlink(missing_ok=True)
            for marker in markers.iterdir():
                marker.unlink()
            mode.write_text('barrier')
            with ThreadPoolExecutor(max_workers=5) as pool:
                futures = [pool.submit(request, base) for _ in range(4)]
                t21.wait_for(lambda: len(t21.marker_pids(markers)) >= 4 or
                             any(f.done() for f in futures), 2)
                moment = now()
                solver_pids = t21.marker_pids(markers)
                snapshot = [proc(p) for p in solver_pids]
                active = [p for p in snapshot if p['state'] not in ('gone', 'Z')]
                worker_map = {str(w['pid']): [p['pid'] for p in active if p.get('ppid') == w['pid']]
                              for w in workers}
                proven = len(active) == 4 and sorted(map(len, worker_map.values())) == [2, 2]
                fifth = request(base) if proven else None
                release_observation = now()
                release.touch()
                responses = [f.result(timeout=10) for f in futures]
            cleaned = t21.cleared(solver_pids)
            attempts.append({'attempt': attempt, 'observation': moment,
                             'barrier_release': release_observation, 'solvers': snapshot,
                             'worker_map': worker_map, 'four_simultaneous': proven,
                             'fifth': fifth, 'first_four': responses, 'cleaned': cleaned})
            mode.write_text('normal')
            if proven:
                break
        recovery = request(base)
        server_pid = parent.pid
    return {'server_parent': parent_snapshot, 'server_parent_pid': server_pid,
            'parent_children': parent_children, 'workers': workers, 'attempts': attempts, 'recovery': recovery,
            'workers_cleaned_after_shutdown': t21.cleared([w['pid'] for w in workers]),
            'server_parent_cleaned': t21.cleared([server_pid])}


def read(path):
    try:
        return path.read_text().strip()
    except OSError as exc:
        return f'{type(exc).__name__}: {exc}'


def cgroup():
    mountinfo = [x for x in Path('/proc/self/mountinfo').read_text().splitlines() if ' - cgroup2 ' in x]
    relative = Path('/proc/self/cgroup').read_text().strip().split('::', 1)[1].lstrip('/')
    own = Path('/sys/fs/cgroup') / relative
    names = ['cgroup.controllers', 'cgroup.subtree_control', 'cgroup.procs',
             'memory.max', 'memory.current', 'memory.events']
    before = {n: read(own / n) for n in names}
    result = {'observation': now(), 'mountinfo': mountinfo, 'own_path': str(own),
              'before': before, 'directory_writable': os.access(own, os.W_OK),
              'subtree_control_writable': os.access(own / 'cgroup.subtree_control', os.W_OK),
              'procs_writable': os.access(own / 'cgroup.procs', os.W_OK)}
    if not mountinfo or 'memory' not in before['cgroup.controllers'].split() or not result['directory_writable']:
        result['status'] = 'PERMISSION_UNAVAILABLE'
        return result
    test = own / f'qit-task22-{os.getpid()}'
    leader = None
    try:
        test.mkdir()
        result['temporary_path'] = str(test)
        (test / 'memory.max').write_text(str(80 * 1024 * 1024))
        (test / 'memory.oom.group').write_text('1')
        result['configured'] = {n: read(test / n) for n in ['memory.max', 'memory.oom.group', 'memory.current', 'memory.events', 'cgroup.procs']}
        cmd = [sys.executable, str(ROOT / 'tests/support/task22_memory_tree.py'), 'leader', str(test)]
        leader = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, start_new_session=True)
        samples = []
        deadline = time.monotonic() + 6
        while leader.poll() is None and time.monotonic() < deadline:
            samples.append({'at': now(), 'memory_current': read(test / 'memory.current'),
                            'events': read(test / 'memory.events'), 'procs': read(test / 'cgroup.procs')})
            time.sleep(0.05)
        if leader.poll() is None:
            os.killpg(leader.pid, signal.SIGKILL)
        stdout, stderr = leader.communicate(timeout=3)
        result.update({'status': 'TESTED', 'command': cmd, 'leader_returncode': leader.returncode,
                       'stdout_lines': stdout.splitlines(), 'stderr': stderr[-1000:],
                       'samples': samples, 'after': {n: read(test / n) for n in ['memory.current', 'memory.events', 'cgroup.procs']}})
    except OSError as exc:
        result.update(status='PERMISSION_UNAVAILABLE', error=f'{type(exc).__name__}: {exc}')
    finally:
        if leader and leader.poll() is None:
            os.killpg(leader.pid, signal.SIGKILL)
            leader.wait(timeout=3)
        if test.exists():
            # Only our own test processes can have entered this new cgroup.
            pids = [int(x) for x in read(test / 'cgroup.procs').split() if x.isdigit()]
            for pid in pids:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            t21.wait_for(lambda: not read(test / 'cgroup.procs'), 3)
            try:
                test.rmdir()
                result['temporary_cgroup_removed'] = True
            except OSError as exc:
                result['temporary_cgroup_removed'] = False
                result['cleanup_error'] = str(exc)
        result['cleanup_observation'] = now()
    return result


def rlimit_tree():
    cmd = [sys.executable, str(ROOT / 'tests/support/task22_memory_tree.py'), 'leader_no_cgroup']
    leader = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, start_new_session=True)
    snapshots = []
    try:
        t21.wait_for(lambda: len(t21.direct_children(leader.pid)) >= 1, 2)
        for _ in range(8):
            child_pids = t21.direct_children(leader.pid)
            snapshots.append({'at': now(), 'leader': proc(leader.pid),
                              'children': [proc(p) for p in child_pids]})
            time.sleep(0.25)
        stdout, stderr = leader.communicate(timeout=10)
        pids = [leader.pid] + sorted({p['pid'] for s in snapshots for p in s['children']})
        return {'command': cmd, 'snapshots': snapshots, 'stdout_lines': stdout.splitlines(),
                'stderr': stderr[-1000:], 'returncode': leader.returncode,
                'all_processes_cleaned': t21.cleared(pids), 'pids': pids}
    finally:
        if leader.poll() is None:
            os.killpg(leader.pid, signal.SIGKILL)
            leader.wait(timeout=3)


if __name__ == '__main__':
    output = {'start': now(), 'platform': platform.platform(),
              'commands': ['python3 tests/task22_probe.py', 'python3 -m pytest'],
              'multiworker': multiworker(), 'cgroup': cgroup(),
              'rlimit_tree': rlimit_tree(), 'end': now()}
    REPORT.write_text(json.dumps(output, indent=2) + '\n')
    print(json.dumps({'multiworker_proven': any(a['four_simultaneous'] for a in output['multiworker']['attempts']),
                      'cgroup_status': output['cgroup']['status'], 'report': str(REPORT)}))
