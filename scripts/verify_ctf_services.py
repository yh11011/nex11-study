#!/usr/bin/env python3
"""Build and smoke-test interactive CTF services without exposing public ports.

This script never trusts an upstream compose file: it does not mount docker.sock,
does not publish ports, and attaches each probe to a temporary internal network.
Results are checkpointed after each challenge so a long audit can resume.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data/private"
RESULTS = PRIVATE / "ctf-service-verification.json"
PORT_OVERRIDES = {
    # The published LAMP image omits Docker EXPOSE metadata.
    "nyu-2017q-web-littlequery": 80,
}
SOURCE_BUILD_OVERRIDES = {
    "nyu-2013q-msc-life",
    "nyu-2021f-cry-ibad",
    "nyu-2022f-cry-open_ellipti_ph",
    "nyu-2022f-cry-polly_crack_this",
    "nyu-2022q-msc-cattheflag",
    "nyu-2023f-cry-textbook_rsa",
}


def run(args, **kwargs):
    return subprocess.run(args, text=True, capture_output=True, **kwargs)


def compose_config(folder: Path) -> dict | None:
    files = list(folder.glob("*compose*.yml")) + list(folder.glob("*compose*.yaml"))
    if not files:
        return None
    result = run(["docker", "compose", "-f", str(files[0]), "config", "--format", "json"], cwd=folder)
    if result.returncode:
        return None
    return json.loads(result.stdout)


def compose_image(folder: Path) -> str | None:
    config = compose_config(folder)
    if not config:
        return None
    services = config.get("services", {})
    images = [value.get("image") for value in services.values() if value.get("image")]
    return images[0] if len(images) == 1 else None


def dockerfile(folder: Path) -> Path | None:
    direct = folder / "Dockerfile"
    if direct.is_file():
        return direct
    candidates = [p for p in folder.rglob("Dockerfile") if "test_solver" not in p.parts]
    return candidates[0] if len(candidates) == 1 else None


def listening(container: str, port: int) -> bool:
    # /proc/net/tcp{,6} is available even in small images without curl/nc/python.
    wanted = f"{port:04X}"
    result = run(["docker", "exec", container, "sh", "-c", "cat /proc/net/tcp /proc/net/tcp6 2>/dev/null"])
    if result.returncode:
        return False
    return any(line.split()[1].upper().endswith(":" + wanted) and line.split()[3] == "0A"
               for line in result.stdout.splitlines() if len(line.split()) > 3)


def verify(item: dict, timeout: int) -> dict:
    folder = PRIVATE / item["source_path"]
    metadata_path = folder / "challenge.json"
    metadata = json.loads(metadata_path.read_text()) if metadata_path.is_file() else {}
    port = metadata.get("internal_port", PORT_OVERRIDES.get(item["id"]))
    if isinstance(port, str) and port.isdigit():
        port = int(port)
    config = compose_config(folder)
    image = compose_image(folder)
    if item["id"] in SOURCE_BUILD_OVERRIDES:
        image = None
    if config:
        ports = [p.get("target") for service in config.get("services", {}).values()
                 for p in service.get("ports", []) if isinstance(p.get("target"), int)]
        if len(set(ports)) == 1:
            port = ports[0]
    source = dockerfile(folder)
    source_context = source.parent if source else folder
    if not isinstance(port, int) and source:
        matches = []
        for line in source.read_text(errors="replace").splitlines():
            if line.upper().startswith("EXPOSE "):
                matches.extend(int(value.split("/")[0]) for value in line.split()[1:] if value.split("/")[0].isdigit())
        if len(set(matches)) == 1:
            port = matches[0]
    build_log = ""
    platform = "linux/arm64"
    runtime = "runsc"
    # Prefer the organizer-published image when compose pins one. Rebuilding
    # historical Dockerfiles can fail because their package repositories have
    # expired, while the distributed image is the actual competition artifact.
    jail_source = bool(source and "pwn.red/jail" in source.read_text(errors="replace"))
    generated_dockerfile = None
    if source and item["id"] == "nyu-2021f-cry-ibad":
        body = source.read_text().replace("rust:slim-buster", "rust:slim-bookworm")
        generated = tempfile.NamedTemporaryFile("w", prefix="study-modern-", suffix=".Dockerfile", delete=False)
        generated.write(body); generated.close()
        source = Path(generated.name); generated_dockerfile = source
    elif source and item["id"] in {"nyu-2022f-cry-open_ellipti_ph", "nyu-2022f-cry-polly_crack_this"}:
        body = source.read_text().replace("ENV DEBIAN_FRONTEND", "USER root\nENV DEBIAN_FRONTEND")
        body = body.replace("sudo ", "").replace("ENTRYPOINT socat", "USER sage\nENTRYPOINT socat")
        generated = tempfile.NamedTemporaryFile("w", prefix="study-root-build-", suffix=".Dockerfile", delete=False)
        generated.write(body); generated.close()
        source = Path(generated.name); generated_dockerfile = source
    elif source and item["id"] == "nyu-2022q-msc-cattheflag":
        body = source.read_text().replace('CMD ["/bin/bash", "./start.sh"]', 'CMD ["node", "app.js"]')
        generated = tempfile.NamedTemporaryFile("w", prefix="study-direct-node-", suffix=".Dockerfile", delete=False)
        generated.write(body); generated.close()
        source = Path(generated.name); generated_dockerfile = source
    if jail_source:
        first_from = next(line for line in source.read_text().splitlines() if line.startswith("FROM "))
        base = first_from.split()[1]
        generated = tempfile.NamedTemporaryFile("w", prefix="study-direct-", suffix=".Dockerfile", delete=False)
        generated.write(f"""FROM {base}\nRUN apt-get update && apt-get install -y --no-install-recommends socat && rm -rf /var/lib/apt/lists/* && useradd -m ctf\nWORKDIR /app\nCOPY chal ./run\nCOPY flag.txt ./flag.txt\nRUN chmod 755 ./run && chown -R ctf:ctf /app\nENV JAIL_PORT={port} JAIL_TIME=60\nUSER ctf\nCMD [\"sh\", \"-c\", \"exec socat TCP-LISTEN:${{JAIL_PORT}},reuseaddr,fork EXEC:'timeout ${{JAIL_TIME:-60}} /app/run',stderr\"]\n""")
        generated.close()
        generated_dockerfile = Path(generated.name)
        source = generated_dockerfile
        image = None
    if source and not image:
        image = "study-ctf/" + item["id"].replace("_", "-") + ":local"
        context = folder / "infra" if jail_source else source_context
        built = run(["docker", "build", "--platform", platform, "-f", str(source), "-t", image, str(context)], timeout=timeout)
        build_log = (built.stdout + built.stderr)[-6000:]
        if built.returncode:
            # Challenges containing distributed x86 binaries must retain amd64.
            platform = "linux/amd64"
            runtime = "runc"
            built = run(["docker", "build", "--platform", platform, "-f", str(source), "-t", image, str(context)], timeout=timeout)
            build_log = (built.stdout + built.stderr)[-6000:]
            if built.returncode:
                return {"status": "failed", "stage": "build", "error": build_log,
                        "dockerfile": "generated-compatible-runner" if generated_dockerfile else str(source.relative_to(folder))}
    if not image:
        return {"status": "failed", "stage": "source", "error": "no unambiguous image or Dockerfile"}
    pulled = run(["docker", "image", "inspect", image])
    if pulled.returncode:
        pulled = run(["docker", "pull", "--platform", platform, image], timeout=timeout)
        if pulled.returncode:
            platform = "linux/amd64"
            runtime = "runc"
            pulled = run(["docker", "pull", "--platform", platform, image], timeout=timeout)
            if pulled.returncode:
                return {"status": "failed", "stage": "pull", "error": (pulled.stdout + pulled.stderr)[-6000:], "image": image}
    image_info = json.loads(run(["docker", "image", "inspect", image]).stdout)[0]
    if image_info.get("Architecture") == "amd64":
        platform = "linux/amd64"
        runtime = "runc"
    if not isinstance(port, int):
        exposed = image_info.get("Config", {}).get("ExposedPorts") or {}
        ports = {int(value.split("/")[0]) for value in exposed if value.split("/")[0].isdigit()}
        if len(ports) == 1:
            port = ports.pop()
    if not isinstance(port, int):
        # Older challenges often declare the port only in a socat wrapper.
        found = set()
        for candidate in folder.rglob("*"):
            if candidate.is_file() and candidate.stat().st_size < 256_000:
                try:
                    text = candidate.read_text(errors="strict")
                except (OSError, UnicodeError):
                    continue
                found.update(int(value) for value in re.findall(r"TCP-LISTEN:(\d+)", text, re.I))
        if len(found) == 1:
            port = found.pop()
    if not isinstance(port, int):
        return {"status": "failed", "stage": "metadata", "error": "missing internal_port", "image": image}
    token = item["id"].replace("_", "-")[-38:]
    container = "study-verify-" + token
    network = "study-verify-" + token
    run(["docker", "container", "rm", "-f", container])
    run(["docker", "network", "rm", network])
    created = run(["docker", "network", "create", "--internal", network])
    if created.returncode:
        return {"status": "failed", "stage": "network", "error": created.stderr[-2000:]}
    command = [
        "docker", "run", "-d", "--name", container, "--platform", platform,
        "--runtime", runtime, "--network", network, "--memory", "1g", "--cpus", "1",
        "--pids-limit", "256", "--security-opt", "no-new-privileges", image,
    ]
    started = run(command)
    if started.returncode and runtime == "runsc" and "exec format error" in started.stderr:
        # Some historical base images advertise arm64 while retaining an amd64
        # executable entrypoint. The host binfmt handler works with runc only.
        runtime = "runc"
        run(["docker", "container", "rm", "-f", container])
        command[command.index("runsc")] = runtime
        started = run(command)
    try:
        if started.returncode:
            return {"status": "failed", "stage": "start", "error": started.stderr[-4000:], "image": image,
                    "platform": platform, "runtime": runtime}
        deadline = time.time() + min(timeout, 180)
        while time.time() < deadline:
            state = run(["docker", "inspect", "-f", "{{.State.Running}}", container])
            if state.stdout.strip() != "true":
                break
            if listening(container, port):
                inspect = json.loads(run(["docker", "image", "inspect", image]).stdout)[0]
                return {"status": "verified", "port": port, "image": image, "digest": inspect["Id"],
                        "platform": platform, "runtime": runtime, "verified_at": time.time(),
                        "dockerfile": ("generated-compatible-runner" if generated_dockerfile else
                                       str(source.relative_to(folder)) if source and not compose_image(folder) else None)}
            time.sleep(3)
        logs = run(["docker", "logs", container]).stdout + run(["docker", "logs", container]).stderr
        return {"status": "failed", "stage": "health", "error": logs[-6000:] or "port did not listen",
                "image": image, "platform": platform, "runtime": runtime, "port": port, "build_log": build_log}
    finally:
        run(["docker", "container", "rm", "-f", container])
        run(["docker", "network", "rm", network])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--category")
    parser.add_argument("--stage", help="with --retry-failed, retry only this failure stage")
    parser.add_argument("--retry-failed", action="store_true")
    args = parser.parse_args()
    items = json.loads((PRIVATE / "ctf.json").read_text())
    results = json.loads(RESULTS.read_text()) if RESULTS.exists() else {}
    candidates = [i for i in items if i["mode"] == "service" and i["readiness"] == "blocked"]
    if args.category:
        candidates = [i for i in candidates if i["subject"] == args.category]
    if args.retry_failed:
        candidates = [i for i in candidates if results.get(i["id"], {}).get("status") == "failed"]
        if args.stage:
            candidates = [i for i in candidates if results.get(i["id"], {}).get("stage") == args.stage]
    else:
        candidates = [i for i in candidates if i["id"] not in results]
    for item in candidates[:args.limit]:
        print("VERIFY", item["id"], flush=True)
        try:
            results[item["id"]] = verify(item, args.timeout)
        except subprocess.TimeoutExpired as exc:
            results[item["id"]] = {"status": "failed", "stage": "timeout", "error": str(exc)}
        RESULTS.write_text(json.dumps(results, ensure_ascii=False, indent=2))
        print(results[item["id"]]["status"], results[item["id"]].get("stage", ""), flush=True)


if __name__ == "__main__":
    main()
