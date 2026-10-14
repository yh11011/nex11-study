#!/usr/bin/env python3
"""Run one smoke-tested challenge on loopback without publishing Docker ports."""
from __future__ import annotations

import argparse
import json
import socketserver
import subprocess
import threading
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data/private"
TOOLS_IMAGE = "study-ctf-tools:1"
RELAY = """import os,select,socket,sys
s=socket.create_connection((sys.argv[1],int(sys.argv[2])),timeout=15);s.settimeout(None)
while True:
 r,_,_=select.select([s,sys.stdin.buffer],[],[],90)
 if not r:break
 for src in r:
  data=s.recv(65536) if src is s else os.read(0,65536)
  if not data:sys.exit(0)
  os.write(1,data) if src is s else s.sendall(data)
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("item_id")
    parser.add_argument("--port", type=int, required=True, help="loopback port exposed to SSH forwarding")
    parser.add_argument("--minutes", type=int, default=90)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535 or not 1 <= args.minutes <= 180:
        parser.error("port must be 1024-65535; duration must be 1-180 minutes")
    results = json.loads((PRIVATE / "ctf-service-verification.json").read_text())
    result = results.get(args.item_id)
    if not result or result.get("status") != "verified":
        raise SystemExit("Challenge has not passed service verification")
    services = result.get("services") if result.get("kind") == "compose" else [{
        "name": "challenge", "image": result["image"], "digest": result["digest"],
        "platform": result["platform"], "environment": {}, "volumes": [],
    }]
    for service in services:
        current = json.loads(subprocess.check_output(["docker", "image", "inspect", service["image"]], text=True))[0]
        if current["Id"] != service["digest"]:
            raise SystemExit(f"Verified image digest changed for {service['name']}; run verification again")
    token = uuid.uuid4().hex[:12]
    containers = []
    relay_container = "study-relay-" + token
    network = "study-play-" + token
    subprocess.run(["docker", "network", "create", "--internal", network],
                   check=True, stdout=subprocess.DEVNULL)
    try:
        hosts = {}
        for service in services:
            container = ("study-play-" + token + "-" + service["name"]).replace("_", "-")[:63]
            command = [
                "docker", "run", "--rm", "-d", "--name", container,
                "--platform", service["platform"], "--runtime", result.get("runtime", "runc"),
                "--network", network, "--network-alias", service["name"],
                "--memory", "1g", "--cpus", "1", "--pids-limit", "256",
                "--security-opt", "no-new-privileges",
            ]
            for alias, address in hosts.items():
                command += ["--add-host", f"{alias}:{address}"]
            for key, value in service.get("environment", {}).items():
                command += ["-e", f"{key}={value}"]
            for volume in service.get("volumes", []):
                command += ["--mount", f"type=bind,src={volume['source']},dst={volume['target']},readonly"]
            if service.get("entrypoint"):
                entry = service["entrypoint"]
                command += ["--entrypoint", entry if isinstance(entry, str) else entry[0]]
            command.append(service["image"])
            if service.get("command"):
                value = service["command"]
                command += value if isinstance(value, list) else ["sh", "-c", value]
            subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
            containers.append(container)
            hosts[service["name"]] = subprocess.check_output([
                "docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", container,
            ], text=True).strip()
        target_name = result.get("target", "challenge")
        target_container = next(name for name in containers if name.endswith("-" + target_name.replace("_", "-")))
        challenge_ip = subprocess.check_output([
            "docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", target_container,
        ], text=True).strip()
        if not challenge_ip:
            raise RuntimeError("challenge container did not receive an internal address")
        subprocess.run([
            "docker", "run", "--rm", "-d", "--name", relay_container,
            "--runtime", "runsc", "--network", network, "--memory", "128m",
            "--cpus", "0.25", "--pids-limit", "64", "--read-only",
            "--security-opt", "no-new-privileges", TOOLS_IMAGE,
            "sleep", str(args.minutes * 60 + 60),
        ], check=True, stdout=subprocess.DEVNULL)
    except Exception:
        subprocess.run(["docker", "container", "rm", "-f", *containers, relay_container],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["docker", "network", "rm", network],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        raise

    class Proxy(socketserver.BaseRequestHandler):
        def handle(self):
            process = subprocess.Popen(
                ["docker", "exec", "-i", relay_container, "python3", "-c", RELAY,
                 challenge_ip, str(result["port"])],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            )
            self.request.settimeout(95)

            def incoming():
                try:
                    while data := self.request.recv(65536):
                        process.stdin.write(data)
                        process.stdin.flush()
                except (OSError, BrokenPipeError):
                    pass
                finally:
                    try:
                        process.stdin.close()
                    except OSError:
                        pass

            threading.Thread(target=incoming, daemon=True).start()
            try:
                while data := process.stdout.read1(65536):
                    self.request.sendall(data)
            except OSError:
                pass
            finally:
                process.terminate()

    class Server(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    try:
        with Server(("127.0.0.1", args.port), Proxy) as server:
            timer = threading.Timer(args.minutes * 60, server.shutdown)
            timer.daemon = True
            timer.start()
            print(json.dumps({"item_id": args.item_id, "listen": f"127.0.0.1:{args.port}",
                              "expires_minutes": args.minutes,
                              "image_digests": [service["digest"] for service in services]}), flush=True)
            server.serve_forever()
    finally:
        subprocess.run(["docker", "container", "rm", "-f", *containers, relay_container],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["docker", "network", "rm", network],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
