"""Smoke-test an installed wheel outside the checkout with no Node executable on PATH."""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener


def smoke():
    cli = shutil.which("pyxray")
    assert cli, "Install the wheel in the active environment first"
    with tempfile.TemporaryDirectory() as folder:
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        env["PATH"] = str(Path(cli).parent)
        if os.name == "nt":
            env["PATH"] += os.pathsep + str(Path(os.environ["SystemRoot"]) / "System32")
        assert not shutil.which("node", path=env["PATH"])
        opts = dict(cwd=folder, env=env)
        capabilities = json.loads(subprocess.check_output([cli, "env-check", "--json"], **opts))
        assert capabilities["readyForPyspy"] and capabilities["hasPsutil"]
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])
        base = "http://127.0.0.1:" + port
        opener = build_opener(ProxyHandler({}))

        def get(path, token=None):
            headers = {"X-Pyxray": token} if token else {}
            with opener.open(Request(base + path, headers=headers), timeout=3) as res:
                return res.read()

        args = [sys.executable, "-I", "-m", "pyxray", "serve", "--port", port, "--reports-dir", folder]
        with subprocess.Popen(args, **opts) as process:
            try:
                for _ in range(100):
                    if process.poll() is not None:
                        raise RuntimeError("Studio failed to start")
                    try:
                        page = get("/")
                        break
                    except URLError:
                        time.sleep(0.1)
                else:
                    raise TimeoutError("Studio did not respond")
                token = re.search(rb'name="session" content="([^"]+)"', page)[1].decode()
                assert len(get("/studio.js")) > 100000
                assert len(get("/studio.css")) > 5000
                report = json.loads(get("/api/v1/reports/fastapi_event_loop_demo", token))
                assert report["schemaVersion"] == "2.0" and report["sources"]
                assert report["meta"]["demo"]
                print("PASS installed CLI, local server, assets and demo without Node")
            finally:
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=10)


if __name__ == "__main__":
    smoke()
