"""Disposable cgroup memory probe; never used by the application."""
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time


def emit(label):
    print(json.dumps({"label": label, "pid": os.getpid(), "ppid": os.getppid(),
                      "time_ns": time.time_ns(), "rss_kib": int(next(
                          x.split()[1] for x in Path('/proc/self/status').read_text().splitlines()
                          if x.startswith('VmRSS:'))),
                      "rlimit_as": resource.getrlimit(resource.RLIMIT_AS)[0]}), flush=True)


if __name__ == '__main__':
    limit = 128 * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    if sys.argv[1] in ('leader', 'leader_no_cgroup'):
        if sys.argv[1] == 'leader':
            Path(sys.argv[2], 'cgroup.procs').write_text(str(os.getpid()))
        emit('leader_joined')
        child = subprocess.Popen([sys.executable, __file__, 'child'], stdout=sys.stdout,
                                 stderr=sys.stderr)
        data = bytearray(20 * 1024 * 1024)
        data[::4096] = b'X' * (len(data[::4096]))
        emit('leader_allocated')
        time.sleep(1)
        # With both processes already resident, this exceeds the small group budget.
        extra = bytearray(48 * 1024 * 1024)
        extra[::4096] = b'X' * len(extra[::4096])
        emit('leader_extra_allocated')
        child.wait(timeout=5)
    else:
        data = bytearray(20 * 1024 * 1024)
        data[::4096] = b'X' * len(data[::4096])
        emit('child_allocated')
        time.sleep(3)
