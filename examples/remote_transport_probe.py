"""Internal transport probe using a reviewed action, never a solving baseline.

The loopback fault proxy forwards one action, reads its actual server response,
then closes the client socket without returning that response. Recovery must
return the same receipt without advancing the environment again.
"""

from __future__ import annotations

import argparse
from http.client import HTTPConnection, HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import threading
from urllib.parse import urlsplit

from embodiverse_client import APIError, RemoteEpisode, TransportError
from embodiverse_client.client import endpoint as validate_endpoint


class LossProxy:
    def __init__(self, upstream):
        self.upstream = urlsplit(validate_endpoint(upstream))
        self.armed = False
        self.lost_response = None
        self.forwarded_actions = 0
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                self.forward()

            def do_POST(self):
                self.forward()

            def forward(self):
                size = int(self.headers.get("Content-Length", "0"))
                if size > 65536:
                    self.send_error(413)
                    return
                body = self.rfile.read(size) if size else None
                cls = (
                    HTTPSConnection
                    if proxy.upstream.scheme == "https"
                    else HTTPConnection
                )
                connection = cls(
                    proxy.upstream.hostname, proxy.upstream.port, timeout=180
                )
                try:
                    headers = {
                        key: self.headers[key]
                        for key in ("Authorization", "Content-Type")
                        if key in self.headers
                    }
                    connection.request(
                        self.command,
                        proxy.upstream.path.rstrip("/") + self.path,
                        body,
                        headers,
                    )
                    reply = connection.getresponse()
                    data = reply.read(32 * 1024 * 1024 + 1)
                    if len(data) > 32 * 1024 * 1024:
                        raise ValueError("Oversized upstream response")
                    if self.command == "POST" and self.path.endswith("/act"):
                        proxy.forwarded_actions += 1
                        if proxy.armed and reply.status == 200:
                            proxy.armed = False
                            proxy.lost_response = json.loads(data)
                            self.connection.shutdown(socket.SHUT_RDWR)
                            self.connection.close()
                            return
                    self.send_response(reply.status)
                    self.send_header(
                        "Content-Type",
                        reply.getheader("Content-Type", "application/json"),
                    )
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                finally:
                    connection.close()

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    @property
    def endpoint(self):
        return f"http://127.0.0.1:{self.server.server_port}"


def rgb_paths(value):
    if isinstance(value, dict):
        if value.get("modality") == "rgb" and isinstance(value.get("url"), str):
            yield value["url"]
        for item in value.values():
            yield from rgb_paths(item)
    elif isinstance(value, list):
        for item in value:
            yield from rgb_paths(item)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", required=True)
    parser.add_argument("--episode-id", required=True)
    parser.add_argument(
        "--action-file",
        type=Path,
        required=True,
        help="Reviewed task-native action object",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--leave-running", action="store_true")
    args = parser.parse_args()
    token = os.environ["EMBODIVERSE_ACCESS_TOKEN"]
    action = json.loads(args.action_file.read_text())
    args.output.mkdir(parents=True, exist_ok=False)
    record = {"purpose": "internal_transport_test_not_task_solving", "passed": False}

    def save(name, value):
        (args.output / name).write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "\n"
        )

    try:
        with LossProxy(args.endpoint) as proxy:
            env = RemoteEpisode(proxy.endpoint, token, args.episode_id, timeout=240)
            assert not env.start()["finished"]
            save("description.json", env.describe())
            before = env.observe()
            save("before.json", before)
            path = next(rgb_paths(before))
            (args.output / "before.png").write_bytes(env.read_media(path))
            step0 = env.status()["control_step"]
            normal = env.act(
                action,
                steps=1,
                reasoning="Internal GPU transport test: reviewed small motion",
            )
            save("action_response.json", normal)
            assert env.status()["control_step"] == step0 + 1

            proxy.armed = True
            try:
                env.act(
                    action,
                    steps=1,
                    reasoning="Internal test: intentionally lose response after execution",
                )
            except TransportError:
                pass
            else:
                raise AssertionError("Expected an actual socket disconnect")
            assert proxy.lost_response is not None and env.pending is not None
            operation, request = env.pending
            step_executed = env.status()["control_step"]
            assert step_executed == step0 + 2
            recovered = env.recover_pending()
            assert recovered == proxy.lost_response["data"]
            assert env.status()["control_step"] == step_executed
            assert env.pending is None

            for body, code in [
                ({**request, "expected_step": step_executed}, "REQUEST_ID_CONFLICT"),
                (
                    {**request, "request_id": request["request_id"] + "-stale"},
                    "STEP_CONFLICT",
                ),
            ]:
                try:
                    env.transport.request(env.prefix + "/" + operation, body)
                except APIError as exc:
                    assert exc.code == code
                else:
                    raise AssertionError("Conflicting action was accepted")
            assert env.status()["control_step"] == step_executed
            after = env.observe()
            save("after.json", after)
            (args.output / "after.png").write_bytes(
                env.read_media(next(rgb_paths(after)))
            )
            for route in ("reset", "model/files", "export"):
                try:
                    env.transport.request(env.prefix + "/" + route, {})
                except APIError:
                    pass
                else:
                    raise AssertionError("Private capability exposed")
            record.update(
                passed=True,
                initial_control_step=step0,
                final_control_step=step_executed,
                normal_action_executed_once=True,
                socket_response_lost_after_execution=True,
                exact_receipt_recovered=True,
                replay_did_not_advance=True,
                conflicting_and_stale_actions_rejected=True,
                private_routes_rejected=True,
            )
            if not args.leave_running:
                save(
                    "termination.json",
                    env.give_up(
                        "Internal transport test completed; not an assembly policy"
                    ),
                )
    finally:
        save("transport_report.json", record)
    print(json.dumps(record, ensure_ascii=False))


if __name__ == "__main__":
    main()
