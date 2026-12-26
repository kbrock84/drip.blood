"""Recreate the worker on a private throwaway Compose volume after SIGKILL."""
import json
import subprocess
import time
import uuid

project = "dripcheck" + uuid.uuid4().hex[:12]


def compose(*args):
    return subprocess.check_output(["docker", "compose", "-p", project, *args],
                                   text=True, timeout=60).strip()


def task(*args):
    return json.loads(compose("exec", "-T", "drip", "drip", *args))["task"]


try:
    compose("run", "--rm", "drip", "init")
    # 'run' creates an independent one-shot container on the test volume.
    cid = compose("run", "--rm", "-d", "-e", "DRIP_TEST_FAULT=accepted", "drip", "serve")
    for _ in range(80):
        log = subprocess.check_output(["docker", "logs", cid], stderr=subprocess.STDOUT, timeout=5)
        if b"drip.blood ready" in log:
            break
        time.sleep(0.1)
    else:
        raise RuntimeError("worker startup failed")
    subprocess.run(["docker", "exec", cid, "drip", "start", "demo", "hello"], check=True, timeout=5)
    for _ in range(80):
        log = subprocess.check_output(["docker", "logs", cid], stderr=subprocess.STDOUT, timeout=5)
        if b"paused accepted" in log:
            break
        time.sleep(0.1)
    else:
        raise RuntimeError("provider did not accept the request")
    subprocess.run(["docker", "kill", cid], check=True, timeout=10)
    compose("up", "-d", "--wait", "--no-build")
    recovered = task("status", "demo")
    if (recovered["state"], recovered["receipt"], recovered["result"]) != ("done", "sim-1", 5):
        raise RuntimeError(recovered)
    if task("start", "demo", "hello") != recovered:
        raise RuntimeError("replay changed the original task")
    task("start", "next", "second")
    if task("status", "next")["receipt"] != "sim-2":
        raise RuntimeError("unexpected additional bill")
    print("Recovered sim-1 after SIGKILL. The next new task received sim-2.")
finally:
    compose("down", "-v", "--remove-orphans", "--timeout", "3")
