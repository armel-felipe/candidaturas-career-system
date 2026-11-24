from __future__ import annotations

import json

from career.services.approved_actions import ApprovedActionExecutor


def test_written_notion_action_is_idempotently_completed(tmp_path):
    action_path = tmp_path / "notion.json"
    action_path.write_text(
        json.dumps(
            {
                "kind": "notion",
                "status": "written",
                "real_write_executed": True,
                "resolved_page_id": "page-624",
                "command_list": [
                    "./scripts/python.sh scripts/notion_sync.py update-from-fit-map-record 624"
                ],
            }
        ),
        encoding="utf-8",
    )
    calls = []

    result = ApprovedActionExecutor(
        tmp_path,
        run_command=lambda command, **kwargs: calls.append(command),
    ).execute(action_path)

    assert result["status"] == "completed"
    assert result["already_executed"] is True
    assert result["resolved_page_id"] == "page-624"
    assert calls == []


def test_notion_command_list_accepts_canonical_unexecuted_command(tmp_path):
    action_path = tmp_path / "notion.json"
    action_path.write_text(
        json.dumps(
            {
                "kind": "notion",
                "status": "pending",
                "command_list": [
                    "./scripts/python.sh scripts/notion_sync.py update-from-fit-map-record 624 --dry-run",
                    "./scripts/python.sh scripts/notion_sync.py update-from-fit-map-record 624",
                ],
            }
        ),
        encoding="utf-8",
    )
    calls = []

    class Result:
        returncode = 0
        stdout = "written"
        stderr = ""

    result = ApprovedActionExecutor(
        tmp_path,
        run_command=lambda command, **kwargs: calls.append(command) or Result(),
    ).execute(action_path)

    assert result["status"] == "completed"
    assert calls == [
        [
            "./scripts/python.sh",
            "scripts/notion_sync.py",
            "update-from-fit-map-record",
            "624",
        ]
    ]


def test_executed_notion_action_with_string_command_is_idempotent(tmp_path):
    action_path = tmp_path / "notion.json"
    action_path.write_text(
        json.dumps(
            {
                "kind": "notion",
                "status": "executed",
                "command": "npm run notion:create-current -- --application-id local-625",
                "dry_run": True,
                "executed_result": {
                    "record_id": 626,
                    "page_id": "page-626",
                },
            }
        ),
        encoding="utf-8",
    )
    calls = []

    result = ApprovedActionExecutor(
        tmp_path,
        run_command=lambda command, **kwargs: calls.append(command),
    ).execute(action_path)

    assert result["status"] == "completed"
    assert result["already_executed"] is True
    assert result["resolved_page_id"] == "page-626"
    assert result["resolved_record_id"] == 626
    assert calls == []


def test_executed_flag_with_resolved_notion_record_is_idempotent(tmp_path):
    action_path = tmp_path / "notion.json"
    action_path.write_text(
        json.dumps(
            {
                "kind": "notion",
                "executed": True,
                "record_id": 627,
                "page_id": "page-627",
                "command": "npm run notion:create-current -- --application-id app-627",
            }
        ),
        encoding="utf-8",
    )
    calls = []

    result = ApprovedActionExecutor(
        tmp_path,
        run_command=lambda command, **kwargs: calls.append(command),
    ).execute(action_path)

    assert result["status"] == "completed"
    assert result["already_executed"] is True
    assert result["resolved_page_id"] == "page-627"
    assert result["resolved_record_id"] == 627
    assert calls == []
