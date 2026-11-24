from __future__ import annotations

import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from career.services import mcp_server  # noqa: E402


def _rpc(port: int, payload: dict, headers: dict | None = None) -> tuple[int, dict]:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/mcp",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            body = response.read()
            return response.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read()
        return exc.code, json.loads(body) if body else {}


@pytest.fixture()
def server(tmp_path):
    calls: list[str] = []

    def fake_runner(message: str) -> dict:
        calls.append(message)
        return {"status": "routed", "channel": "mcp", "message": message, "executed": True}

    manager = mcp_server.JobManager(root=tmp_path, runner=fake_runner)
    httpd = mcp_server.build_server("127.0.0.1", 0, manager=manager)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    httpd.calls = calls  # type: ignore[attr-defined]
    try:
        yield httpd
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def _tool_text(response: dict) -> dict:
    result = response["result"]
    return json.loads(result["content"][0]["text"])


def test_initialize_advertises_tools(server):
    _, payload = _rpc(server.server_address[1], {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t"}},
    })
    result = payload["result"]
    assert result["protocolVersion"] == "2025-06-18"
    assert result["capabilities"]["tools"]["listChanged"] is False
    assert result["serverInfo"]["name"] == "career-mcp"
    assert "career_request" in result["instructions"]


def test_notification_returns_accepted(server):
    status, payload = _rpc(server.server_address[1], {
        "jsonrpc": "2.0",
        "method": "notifications/initialized",
    })
    assert status == 202
    assert payload == {}


def test_tools_list_contract(server):
    _, payload = _rpc(server.server_address[1], {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/list",
        "params": {},
    })
    names = {tool["name"] for tool in payload["result"]["tools"]}
    assert names == {
        "career_request",
        "career_route",
        "career_job_status",
        "career_saved_jobs",
        "career_status",
        "career_read_artifact",
    }
    for tool in payload["result"]["tools"]:
        assert tool["inputSchema"]["type"] == "object"
        assert tool["description"]


def test_unknown_method_is_jsonrpc_error(server):
    _, payload = _rpc(server.server_address[1], {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "resources/list",
    })
    assert payload["error"]["code"] == -32601


def test_career_request_runs_job_and_persists(server, tmp_path):
    status, payload = _rpc(server.server_address[1], {
        "jsonrpc": "2.0",
        "id": 4,
        "method": "tools/call",
        "params": {
            "name": "career_request",
            "arguments": {"message": "status das vagas", "wait_seconds": 10},
        },
    })
    assert status == 200
    result = payload["result"]
    assert result["isError"] is False
    job = json.loads(result["content"][0]["text"])
    assert job["status"] == "completed"
    assert job["result"]["executed"] is True
    assert server.calls == ["status das vagas"]
    assert list((tmp_path / ".career-state" / "mcp" / "jobs").glob("*/job.json"))

    _, status_payload = _rpc(server.server_address[1], {
        "jsonrpc": "2.0",
        "id": 5,
        "method": "tools/call",
        "params": {"name": "career_job_status", "arguments": {"job_id": job["job_id"]}},
    })
    detail = json.loads(status_payload["result"]["content"][0]["text"])
    assert detail["job_id"] == job["job_id"]
    assert "log_tail" in detail


def test_career_saved_jobs_uses_deterministic_route(server):
    status, payload = _rpc(server.server_address[1], {
        "jsonrpc": "2.0",
        "id": 10,
        "method": "tools/call",
        "params": {"name": "career_saved_jobs", "arguments": {}},
    })
    assert status == 200
    job = json.loads(payload["result"]["content"][0]["text"])
    assert job["status"] == "completed"
    assert server.calls[-1] == "lista minhas vagas salvas no linkedin"


def test_career_request_serializes_runner_errors(server):
    def boom(message: str) -> dict:
        raise mcp_server.ToolError("canonical_command_failed: exit 1")

    server.context.manager.runner = boom
    _, payload = _rpc(server.server_address[1], {
        "jsonrpc": "2.0",
        "id": 6,
        "method": "tools/call",
        "params": {"name": "career_request", "arguments": {"message": "x", "wait_seconds": 10}},
    })
    job = json.loads(payload["result"]["content"][0]["text"])
    assert job["status"] == "failed"
    assert "canonical_command_failed" in job["error"]


def test_career_status_lists_active_applications(server, monkeypatch):
    monkeypatch.setattr(
        mcp_server,
        "_run_cli",
        lambda args, timeout: {
            "applications": [
                {
                    "application_id": "local_1",
                    "company": "Acme",
                    "role": "Head de Operações",
                    "updated_at": "2026-11-01T10:00:00+00:00",
                }
            ],
            "count": 1,
        },
    )
    _, payload = _rpc(server.server_address[1], {
        "jsonrpc": "2.0",
        "id": 7,
        "method": "tools/call",
        "params": {"name": "career_status", "arguments": {"query": "acme"}},
    })
    data = _tool_text(payload)
    assert data["count"] == 1
    assert data["applications"][0]["company"] == "Acme"


def test_career_read_artifact_blocks_traversal(server, tmp_path, monkeypatch):
    state = tmp_path / "state"
    app_dir = state / "applications_v2" / "local_1"
    app_dir.mkdir(parents=True)
    (app_dir / "fit_map.json").write_text('{"nota_aderencia": 7.5}', encoding="utf-8")
    monkeypatch.setattr(mcp_server, "CAREER_STATE", state)
    monkeypatch.setattr(mcp_server, "OUTPUTS", tmp_path / "outputs")

    _, payload = _rpc(server.server_address[1], {
        "jsonrpc": "2.0",
        "id": 8,
        "method": "tools/call",
        "params": {
            "name": "career_read_artifact",
            "arguments": {"application_id": "local_1", "name": "../../notes.txt"},
        },
    })
    assert payload["result"]["isError"] is True
    assert "inválido" in payload["result"]["content"][0]["text"]

    _, ok_payload = _rpc(server.server_address[1], {
        "jsonrpc": "2.0",
        "id": 9,
        "method": "tools/call",
        "params": {
            "name": "career_read_artifact",
            "arguments": {"application_id": "local_1", "name": "fit_map.json"},
        },
    })
    data = _tool_text(ok_payload)
    assert data["bytes"] > 0
    assert data["sha256"]
    assert "nota_aderencia" in data["content"]


def test_token_and_origin_guards(tmp_path):
    manager = mcp_server.JobManager(root=tmp_path, runner=lambda message: {"ok": True})
    httpd = mcp_server.build_server("127.0.0.1", 0, manager=manager, token="s3cret")
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]
    try:
        status, _ = _rpc(port, {"jsonrpc": "2.0", "id": 1, "method": "ping"})
        assert status == 401

        status, payload = _rpc(
            port,
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            headers={"Authorization": "Bearer s3cret"},
        )
        assert status == 200
        assert payload["result"] == {}

        status, _ = _rpc(
            port,
            {"jsonrpc": "2.0", "id": 3, "method": "ping"},
            headers={"Authorization": "Bearer s3cret", "Origin": "https://evil.example"},
        )
        assert status == 403
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def test_cors_allows_private_webui_origin(tmp_path):
    manager = mcp_server.JobManager(root=tmp_path, runner=lambda message: {"ok": True})
    httpd = mcp_server.build_server("127.0.0.1", 0, manager=manager)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]
    origin = "http://100.71.145.119:18080"
    try:
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/mcp",
            method="OPTIONS",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type, mcp-protocol-version",
            },
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            assert response.status == 204
            assert response.headers["Access-Control-Allow-Origin"] == origin
            assert "mcp-protocol-version" in response.headers["Access-Control-Allow-Headers"]
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def test_public_origin_is_rejected(tmp_path):
    manager = mcp_server.JobManager(root=tmp_path, runner=lambda message: {"ok": True})
    httpd = mcp_server.build_server("127.0.0.1", 0, manager=manager)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]
    try:
        status, _ = _rpc(
            port,
            {"jsonrpc": "2.0", "id": 1, "method": "ping"},
            headers={"Origin": "https://evil.example"},
        )
        assert status == 403
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def test_compact_preserves_menu_item_fields():
    payload = {
        "status": "completed",
        "result": {
            "result": {
                "sections": [
                    {"id": "s", "items": [{"id": "a", "title": "A", "prompt": "p"}]}
                ]
            }
        },
    }
    out = mcp_server.compact(payload, depth=12, max_items=30, max_string=2000)
    item = out["result"]["result"]["sections"][0]["items"][0]
    assert item["title"] == "A"
    assert item["prompt"] == "p"


def test_compact_truncates_long_payloads():
    payload = {"content": "x" * 5000, "items": list(range(40))}
    result = mcp_server.compact(payload, max_string=100, max_items=5)
    assert result["content"].startswith("x" * 100)
    assert len(result["items"]) == 5
