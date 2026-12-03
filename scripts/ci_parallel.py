"""Run checks side by side and report each one whole (.github/workflows/ci.yml).

    python3 scripts/ci_parallel.py "Tests=python3 -m unittest discover -s tests -t ." \
        "Links=python3 scripts/check_links.py"

Each argument is NAME=COMMAND, run by the shell. The checks start
together; as each ends, its output is printed in a folded group of the
Actions log under its name and time. The exit status is 1 if any failed,
and the failures are named last.
"""
import subprocess
import sys
import tempfile
import time


def main(args):
    jobs = []
    for arg in args:
        name, _, command = arg.partition("=")
        if not command:
            sys.exit(f"ci_parallel: {arg!r} is not NAME=COMMAND")
        out = tempfile.TemporaryFile()
        proc = subprocess.Popen(command, shell=True, stdout=out, stderr=subprocess.STDOUT)
        jobs.append((name, proc, out, time.time()))
    failed, waiting = [], list(jobs)
    while waiting:
        done = [j for j in waiting if j[1].poll() is not None]
        if not done:
            time.sleep(1)
            continue
        name, proc, out, start = done[0]
        waiting.remove(done[0])
        status = proc.returncode
        out.seek(0)
        result = "ok" if status == 0 else f"FAILED, exit {status}"
        print(f"::group::{name} ({result}, {time.time() - start:.0f} s)", flush=True)
        sys.stdout.buffer.write(out.read())
        print("::endgroup::", flush=True)
        if status:
            failed.append(name)
    for name in failed:
        print(f"::error::{name} failed (open its group above)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
