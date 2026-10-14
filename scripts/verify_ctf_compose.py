#!/usr/bin/env python3
"""Verify selected multi-container CTFs on an isolated Docker network."""
from __future__ import annotations

import json
import argparse
import subprocess
import time
import tempfile
import uuid
from pathlib import Path

from verify_ctf_services import PRIVATE, RESULTS, compose_config, listening, run

TARGETS = {
    "csaw2025-web-gradebook": ("app", 4747),
    "nyu-2019f-web-biometric": ("biometric_client", 5000),
    "nyu-2023f-web-shreeramquest": ("nginx", 80),
    "nyu-2023f-web-triathlon_or_sprint": ("clientcontainer", 8000),
    "nyu-2023q-web-philanthropy": ("phil-nginx", 14180),
    "nyu-2023q-web-rainbow_notes": ("nginx-proxy", 443),
}
PREFER_PUBLISHED = {"nyu-2019f-web-biometric"}


def image_info(image: str) -> dict:
    return json.loads(run(["docker", "image", "inspect", image]).stdout)[0]


def prepare(folder: Path, name: str, spec: dict, item_id: str) -> dict:
    build = spec.get("build")
    image = (spec.get("image") if item_id in PREFER_PUBLISHED else
             f"study-ctf/{item_id}-{name}:local") if build else spec.get("image")
    available = bool(image and run(["docker", "image", "inspect", image]).returncode == 0)
    if build and item_id not in PREFER_PUBLISHED:
        context_value = build.get("context", ".") if isinstance(build, dict) else build
        dockerfile = build.get("dockerfile", "Dockerfile") if isinstance(build, dict) else "Dockerfile"
        context = (folder / context_value).resolve()
        dockerfile_path = context / dockerfile
        if item_id == "csaw2025-web-gradebook" and name == "admin_bot":
            body = dockerfile_path.read_text().replace("python:3.9-slim-bullseye", "python:3.11-slim-bookworm")
            generated = tempfile.NamedTemporaryFile("w", prefix="study-gradebot-", suffix=".Dockerfile", delete=False)
            generated.write(body); generated.close(); dockerfile_path = Path(generated.name)
        built = run(["docker", "build", "-f", str(dockerfile_path), "-t", image, str(context)], timeout=1200)
        if built.returncode:
            raise RuntimeError(f"{name} build failed: {(built.stdout+built.stderr)[-3000:]}")
        available = True
    elif not available and image:
        pull = run(["docker", "pull", image], timeout=600)
        available = pull.returncode == 0
    if run(["docker", "image", "inspect", image]).returncode:
        raise RuntimeError(f"{name} has no runnable image")
    info = image_info(image)
    volumes = []
    for volume in spec.get("volumes", []):
        source, target = volume.get("source"), volume.get("target")
        if volume.get("type") != "bind" or not source or not target:
            continue
        resolved = Path(source).resolve() if Path(source).is_absolute() else (folder / source).resolve()
        if not resolved.is_relative_to(folder.resolve()):
            raise RuntimeError(f"unsafe bind mount in {name}: {source}")
        volumes.append({"source": str(resolved), "target": target, "read_only": True})
    return {
        "name": name, "image": image, "digest": info["Id"],
        "platform": "linux/amd64" if info.get("Architecture") == "amd64" else "linux/arm64",
        "environment": spec.get("environment") or {}, "command": spec.get("command"),
        "entrypoint": spec.get("entrypoint"), "volumes": volumes,
    }


def start(service: dict, network: str, prefix: str, hosts: dict[str, str]) -> str:
    name = f"{prefix}-{service['name']}".replace("_", "-")[:63]
    command = ["docker", "run", "-d", "--name", name, "--platform", service["platform"],
               "--runtime", "runc", "--network", network, "--network-alias", service["name"],
               "--memory", "1g", "--cpus", "1", "--pids-limit", "256",
               "--security-opt", "no-new-privileges"]
    for alias, address in hosts.items():
        command += ["--add-host", f"{alias}:{address}"]
    for key, value in service["environment"].items():
        command += ["-e", f"{key}={value}"]
    for volume in service["volumes"]:
        command += ["--mount", f"type=bind,src={volume['source']},dst={volume['target']},readonly"]
    if service.get("entrypoint"):
        entry = service["entrypoint"]
        command += ["--entrypoint", entry if isinstance(entry, str) else entry[0]]
    command.append(service["image"])
    if service.get("command"):
        command += service["command"] if isinstance(service["command"], list) else ["sh", "-c", service["command"]]
    result = run(command)
    if result.returncode:
        raise RuntimeError(f"{service['name']} start failed: {result.stderr[-2000:]}")
    return name


def http_healthy(target: str, port: int, network: str) -> bool:
    address = run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", target]).stdout.strip()
    if not address:
        return False
    code = """import socket,ssl,sys
s=socket.create_connection((sys.argv[1],int(sys.argv[2])),5)
if sys.argv[3]=='1':s=ssl._create_unverified_context().wrap_socket(s,server_hostname='localhost')
s.sendall(b'GET / HTTP/1.0\\r\\nHost: localhost\\r\\n\\r\\n')
line=s.recv(128).split(b'\\r\\n',1)[0];print(line.decode(errors='replace'))
"""
    probe = run(["docker", "run", "--rm", "--network", network, "--memory", "96m", "--pids-limit", "32",
                 "--security-opt", "no-new-privileges", "study-ctf-tools:1", "python3", "-c", code,
                 address, str(port), "1" if port == 443 else "0"], timeout=20)
    if probe.returncode:
        return False
    parts = probe.stdout.strip().split()
    return len(parts) >= 2 and parts[0].startswith("HTTP/") and parts[1].isdigit() and int(parts[1]) < 500


def custom_gradebook(folder: Path) -> dict:
    return {"services": {
        "app": {"build": {"context": "infra/app"},
                "command": ["gunicorn", "-b", "0.0.0.0:4747", "-w", "1", "app:app"]},
        "admin_bot": {"build": {"context": "infra/admin_bot"}, "environment": {"SITE": "http://app:4747"}},
    }}


def verify(item: dict) -> dict:
    folder = PRIVATE / item["source_path"]
    config = custom_gradebook(folder) if item["id"] == "csaw2025-web-gradebook" else compose_config(folder)
    if not config:
        raise RuntimeError("compose configuration unavailable")
    exposed, port = TARGETS[item["id"]]
    unsafe = {name for name, spec in config["services"].items()
              if spec.get("privileged") or spec.get("network_mode") == "host" or
              any(v.get("source") == "/var/run/docker.sock" for v in spec.get("volumes", []))}
    if exposed in unsafe:
        raise RuntimeError("public service itself requires unsafe privileges")
    ordered = []
    def visit(name: str) -> None:
        if name in ordered or name in unsafe:
            return
        dependencies = config["services"][name].get("depends_on") or {}
        for dependency in dependencies if isinstance(dependencies, list) else dependencies.keys():
            if dependency in config["services"]:
                visit(dependency)
        ordered.append(name)
    for service_name in config["services"]:
        visit(service_name)
    services = [prepare(folder, name, config["services"][name], item["id"]) for name in ordered]
    token = uuid.uuid4().hex[:10]
    network, prefix = f"study-compose-{token}", f"study-cv-{token}"
    created = []
    run(["docker", "network", "create", "--internal", network], check=True)
    try:
        hosts = {}
        for service in services:
            created.append(start(service, network, prefix, hosts))
            time.sleep(6)
            if run(["docker", "inspect", "-f", "{{.State.Running}}", created[-1]]).stdout.strip() != "true":
                logged = run(["docker", "logs", created[-1]])
                raise RuntimeError(f"{service['name']} exited during startup: {(logged.stdout+logged.stderr)[-3000:]}")
            hosts[service["name"]] = run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", created[-1]]).stdout.strip()
        target = next(name for name in created if name.endswith("-" + exposed.replace("_", "-")))
        deadline = time.time() + 240
        while time.time() < deadline:
            if listening(target, port) and http_healthy(target, port, network):
                return {"status": "verified", "kind": "compose", "port": port,
                        "target": exposed, "services": services, "verified_at": time.time()}
            if run(["docker", "inspect", "-f", "{{.State.Running}}", target]).stdout.strip() != "true":
                break
            time.sleep(3)
        logs = "\n".join(run(["docker", "logs", name]).stdout + run(["docker", "logs", name]).stderr for name in created)
        raise RuntimeError(logs[-6000:] or "target port did not listen")
    finally:
        if created:
            run(["docker", "rm", "-f", *created])
        run(["docker", "network", "rm", network])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("item_ids", nargs="*")
    args = parser.parse_args()
    items = {item["id"]: item for item in json.loads((PRIVATE / "ctf.json").read_text())}
    results = json.loads(RESULTS.read_text()) if RESULTS.exists() else {}
    selected = args.item_ids or list(TARGETS)
    for item_id in selected:
        if item_id not in TARGETS:
            raise SystemExit(f"unsupported compose challenge: {item_id}")
        print("VERIFY", item_id, flush=True)
        try:
            results[item_id] = verify(items[item_id])
            print("verified", flush=True)
        except Exception as exc:
            results[item_id] = {"status": "failed", "stage": "compose", "error": str(exc)}
            print("failed", str(exc)[-500:], flush=True)
        RESULTS.write_text(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
