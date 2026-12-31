#!/usr/bin/env python3
"""Create a named Colab session, preferably through the official Colab API.

    new_session.py NAME [--gpu T4|L4|G4|A100|H100 | --tpu v5e1|v6e1] [--high-mem]
    new_session.py --list        show which machines the account may use (read-only)

The API needs the ID of a Google Cloud project of the user's own, with the Colab
API enabled. It is read from --project, then $COLAB_PROJECT_ID, then
auth/project.json in the skill. Without one, `colab new` is used instead.

Exactly one machine is requested. The API waits up to about three minutes and then
gives a reason. If anything fails after the request, the machine is removed again,
so allow at least 300 seconds before stopping this script from outside.

Exit codes: 0 session ready, 1 failed, 3 Colab had no machine to give,
4 the project ID or its Colab API is not set up.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

API = "https://colaboratory.googleapis.com/v1beta/"
ENABLE_URL = "https://console.cloud.google.com/apis/library/colaboratory.googleapis.com"
PROJECT_FILE = Path(__file__).resolve().parent.parent / "auth" / "project.json"
WAIT_SECONDS = 240
NO_MACHINE = {"NO_RUNTIMES", "DEADLINE_EXCEEDED"}
SETUP_REASONS = {"SERVICE_DISABLED", "USER_PROJECT_DENIED", "CONSUMER_INVALID"}


class ApiError(Exception):
    def __init__(self, message: str, reasons: list[str]):
        super().__init__(message)
        self.reasons = reasons


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create a named Colab session.")
    parser.add_argument("name", nargs="?", help="session name, as used with `colab -s`")
    machine = parser.add_mutually_exclusive_group()
    machine.add_argument("--gpu", type=str.upper, choices=("T4", "L4", "G4", "A100", "H100"))
    machine.add_argument("--tpu", type=str.lower, choices=("v5e1", "v6e1"))
    parser.add_argument("--high-mem", action="store_true")
    parser.add_argument("--auth", choices=("oauth2", "adc"), default="oauth2")
    parser.add_argument("--project", help="Google Cloud project ID (default: see above)")
    parser.add_argument("--list", action="store_true", help="list machines instead of creating a session")
    args = parser.parse_args()
    if not args.list and not args.name:
        parser.error("a session name is required")
    return args


def find_project(given: str | None) -> str | None:
    project = given or os.environ.get("COLAB_PROJECT_ID")
    if not project and PROJECT_FILE.is_file():
        try:
            project = json.loads(PROJECT_FILE.read_text(encoding="utf-8")).get("project_id")
        except (OSError, ValueError, AttributeError):
            sys.exit(f"{PROJECT_FILE} is not valid; compare it with project.json.example.")
    project = str(project or "").strip()
    return project if project and "<" not in project else None


def find_colab() -> str:
    path = shutil.which("colab", path=f"{Path.home()}/.local/bin{os.pathsep}{os.environ.get('PATH', '')}")
    if not path:
        sys.exit("The Colab CLI is not installed; run scripts/install_cli.sh first.")
    return path


def new_with_cli(args: argparse.Namespace, colab: str) -> int:
    print("No Google Cloud project ID is set, so the session is requested with `colab new`.", flush=True)
    command = [colab, f"--auth={args.auth}", "new", "-s", args.name]
    command += ["--gpu", args.gpu] if args.gpu else ["--tpu", args.tpu] if args.tpu else []
    command += ["--high-mem"] if args.high_mem else []
    # The CLI sends up to four requests by default. Repeated failures may get an account blocked.
    return subprocess.run(command, env={"COLAB_CLI_ASSIGN_RETRIES": "1", **os.environ}).returncode


def use_cli_python(colab: str) -> None:
    """Restart in the CLI's own environment, where its login and session store are importable."""
    try:
        import colab_cli  # noqa: F401
    except ImportError:
        python = Path(os.path.realpath(colab)).parent / "python"
        if not python.exists() or os.environ.get("_COLAB_SKILL_RESTARTED"):
            sys.exit("Could not find the Python environment of the Colab CLI.")
        os.environ["_COLAB_SKILL_RESTARTED"] = "1"
        os.execv(python, [str(python), *sys.argv])


class Api:
    def __init__(self, client, project: str):
        self.session = client.session
        self.headers = {"x-goog-user-project": project, "Accept": "application/json"}

    def call(self, method: str, path: str, timeout: int = 60, **kwargs) -> dict:
        try:
            response = self.session.request(method, API + path, headers=self.headers, timeout=timeout, **kwargs)
        except OSError as exc:  # requests' exceptions derive from OSError
            raise ApiError(f"no connection to the Colab API ({type(exc).__name__})", []) from exc
        try:
            body = response.json()
        except ValueError:
            body = {}
        if not response.ok:
            error = body.get("error", {})
            raise ApiError(f"HTTP {response.status_code}: {error.get('message', 'no details')[:400]}", reasons(error))
        return body


def reasons(error: dict) -> list[str]:
    return [d["reason"] for d in error.get("details", []) if d.get("reason")]


def label(key: dict) -> str:
    name = key.get("accelerator", "NONE")
    return ("CPU" if name == "NONE" else name) + (" high-mem" if key.get("shape") == "SHAPE_HIGHMEM" else "")


def wait_until_ready(api: Api, operation: dict) -> None:
    deadline = time.monotonic() + WAIT_SECONDS
    while not operation.get("done"):
        if time.monotonic() > deadline:
            raise ApiError("Colab gave no answer in time", ["DEADLINE_EXCEEDED"])
        started = time.monotonic()
        operation = api.call("GET", operation["name"] + ":wait", params={"timeout": "30s"})
        if not operation.get("done") and time.monotonic() - started < 5:
            time.sleep(5)
    if "error" in operation:
        error = operation["error"]
        raise ApiError(error.get("message", "unknown error")[:400], reasons(error))


def register(state, api: Api, runtime_id: str, name: str) -> None:
    """Record the runtime in the CLI, which knows it by an endpoint name the API does not return."""
    from colab_cli.state import SessionState

    url = api.call("GET", f"runtimes/{runtime_id}")["connectionInfo"]["url"].rstrip("/")
    for _ in range(6):
        for item in state.client._list_assignments_tunnel():
            proxy = item.runtime_proxy_info
            if proxy and proxy.url.rstrip("/") == url:
                state.store.add(SessionState(
                    name=name, token=proxy.token, url=proxy.url, endpoint=item.endpoint,
                    token_expires_at=proxy.expires_at(), variant=item.variant.name,
                    accelerator=item.accelerator.value, machine_shape=item.machine_shape.name,
                ))
                return
        time.sleep(3)
    raise ApiError("the machine started, but the CLI does not list it", [])


def remove(api: Api, runtime_id: str) -> None:
    try:
        api.call("DELETE", f"runtimes/{runtime_id}", params={"allowMissing": "true"})
    except Exception as exc:  # noqa: BLE001 - the user has to hear about a machine left running
        print(f"WARNING: could not remove runtime {runtime_id} ({exc}). Check `colab sessions`.", file=sys.stderr)


def new_with_api(args: argparse.Namespace, state, api: Api) -> int:
    if not hasattr(state.client, "_list_assignments_tunnel"):
        sys.exit("This CLI version is not supported by new_session.py; use `colab new`.")
    if state.store.get(args.name) is not None:
        sys.exit(f"Session '{args.name}' already exists; choose another name or stop it first.")

    accelerator = args.gpu or (args.tpu or "none").upper()
    shape = "SHAPE_HIGHMEM" if args.high_mem else "SHAPE_STANDARD"
    specs = api.call("GET", "runtimespecs").get("runtimeSpecs", [])
    match = next((s for s in specs if s["key"].get("accelerator") == accelerator and s["key"].get("shape") == shape), None)
    if match is None or not match.get("eligible"):
        print(f"This account may not use {label({'accelerator': accelerator, 'shape': shape})}; see --list.", file=sys.stderr)
        return 1

    runtime_id = "skill-" + uuid.uuid4().hex[:12]
    started = time.monotonic()
    print(f"Requesting {label(match['key'])} through the Colab API...", flush=True)
    try:
        operation = api.call(
            "POST", "runtimes",
            params={"runtimeId": runtime_id, "requestId": str(uuid.uuid4())},
            json={"runtimeSpec": match["key"]},
        )
        wait_until_ready(api, operation)
        register(state, api, runtime_id, args.name)
    except BaseException:
        remove(api, runtime_id)
        raise
    print(f"Session '{args.name}' is ready after {time.monotonic() - started:.0f} s.")
    return 0


def main() -> int:
    args = parse_args()
    colab = find_colab()
    project = find_project(args.project)
    if project is None:
        if args.list:
            print("--list needs a Google Cloud project ID.", file=sys.stderr)
            return 4
        return new_with_cli(args, colab)

    use_cli_python(colab)
    from colab_cli.auth import AuthProvider
    from colab_cli.common import state

    state.auth_provider = AuthProvider(args.auth)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("Stopped."))
    try:
        api = Api(state.client, project)
        if args.list:
            for spec in api.call("GET", "runtimespecs").get("runtimeSpecs", []):
                print("yes" if spec.get("eligible") else "no ", label(spec["key"]))
            return 0
        return new_with_api(args, state, api)
    except ApiError as exc:
        print(f"Failed: {', '.join(exc.reasons) or 'error'}: {exc}", file=sys.stderr)
        if SETUP_REASONS & set(exc.reasons):
            print(f"Check the project ID and enable the Colab API in that project: {ENABLE_URL}", file=sys.stderr)
            return 4
        return 3 if NO_MACHINE & set(exc.reasons) else 1


if __name__ == "__main__":
    raise SystemExit(main())
