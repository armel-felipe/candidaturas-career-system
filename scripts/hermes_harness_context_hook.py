#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import os
import sys

from _bootstrap import bootstrap

ROOT = bootstrap()

from career.services import application_context as application_context_service
from telegram_harness_adapter import _dispatch_metadata, dispatch_harness_job


def reply_state_path(session_id: str) -> str:
    digest = hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:24]
    hermes_home = os.environ.get("HERMES_HOME") or str(os.path.expanduser("~/.hermes"))
    return os.path.join(hermes_home, "state", "career-harness-replies", f"{digest}.json")


def clear_transform_reply(session_id: str) -> None:
    try:
        os.unlink(reply_state_path(session_id))
    except FileNotFoundError:
        pass


def write_transform_reply(session_id: str, turn_id: str, reply_text: str) -> None:
    path = reply_state_path(session_id)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(
            {"session_id": session_id, "turn_id": turn_id, "reply_text": reply_text},
            handle,
            ensure_ascii=False,
        )
    os.replace(temporary, path)


def build_context(result: dict) -> str:
    reply_text = result.get("reply_text")
    if isinstance(reply_text, str) and reply_text.strip():
        return (
            "O HarnessSupervisor ja processou esta mensagem. "
            "Se nenhum plugin substituir sua saida, responda exatamente com o texto abaixo, "
            "sem prefixos, sem sufixos e sem reformular:\n"
            f"<<CAREER_HARNESS_REPLY>>\n{reply_text.strip()}\n<</CAREER_HARNESS_REPLY>>"
        )
    compact = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    return (
        "O HarnessSupervisor ja processou e executou esta mensagem. "
        "Nao use ferramentas e nao repita o workflow. "
        "Responda ao usuario apenas com um resumo claro deste resultado JSON:\n"
        + compact
    )


def build_block_message(result: dict) -> str:
    request_id = str(result.get("request_id") or result.get("message_id") or "unknown")
    status = str(result.get("status") or "blocked")
    reason = str(result.get("blocker_reason") or "supervisor_dispatch")
    if status == "awaiting_agent":
        return (
            "Solicitação recebida pelo HarnessSupervisor e em processamento. "
            f"O resultado será enviado neste Telegram quando estiver pronto "
            f"(request_id={request_id})."
        )
    return (
        "HarnessSupervisor bloqueou o turno para impedir execução fora do fluxo "
        f"canônico (status={status}, reason={reason}, request_id={request_id})."
    )


def should_intercept(message: str) -> bool:
    text = " ".join(str(message or "").strip().split())
    # The live hook dispatches all turns to the supervisor.  In particular,
    # never consult legacy pending/menu files here: an old file must not grant
    # itself authority to capture a new Telegram message.
    lowered = text.casefold()
    return any(
        marker in lowered
        for marker in (
            "vaga", "currículo", "curriculo", "candidatura", "notion",
            "linkedin", "cv", "carta", "pitch", "status", "olá", "ola",
        )
    )


def _compact_conversation_history(history: object) -> list[dict[str, str]]:
    """Keep a bounded, text-only transcript for the supervisory worker."""
    if not isinstance(history, list):
        return []
    compact: list[dict[str, str]] = []
    remaining = 12000
    for item in history[-12:]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").strip()
        content = item.get("content")
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            parts = []
            for block in content:
                if isinstance(block, dict) and isinstance(block.get("text"), str):
                    parts.append(block["text"])
                elif isinstance(block, str):
                    parts.append(block)
            text = "\n".join(parts)
        else:
            text = ""
        text = " ".join(text.split())
        if not role or not text or remaining <= 0:
            continue
        text = text[: min(2400, remaining)]
        compact.append({"role": role, "content": text})
        remaining -= len(text)
    return compact


def _hook_failure_result(exc: Exception, payload: dict) -> dict:
    message_id = str(payload.get("message_id") or "unknown")
    return {
        "status": "blocked",
        "kind": "harness_hook_failure",
        "request_id": message_id,
        "message_id": message_id,
        **_dispatch_metadata(payload, "blocked"),
        "blocker_reason": "harness_execution_failed",
        "error_type": type(exc).__name__,
        "error": str(exc)[:500],
    }


def _emit_block(result: dict) -> None:
    context = build_context(result)
    print(
        json.dumps(
            {
                "action": "block",
                "decision": "block",
                "message": build_block_message(result),
                "context": context,
                "harness_result": result,
            },
            ensure_ascii=False,
            default=str,
        )
    )


def main() -> int:
    if os.environ.get("CAREER_HARNESS_SUBAGENT") == "1":
        # Subagents are already inside a supervisor-owned worker.  The
        # parent worker remains the sole dispatcher; the nested pre-LLM hook
        # must therefore be a silent no-op rather than a second block.
        return 0
    dispatch_payload = {
        "message_id": "unknown",
        "message": "",
        "session_id": "telegram",
        "turn_id": "",
        "runtime_context": {
            "runtime": "hermes",
            "profile_id": None,
            "session_id": "telegram",
            "turn_id": "",
            "application_id": None,
            "run_id": None,
        },
    }
    try:
        payload = json.load(sys.stdin)
        extra = payload.get("extra") if isinstance(payload.get("extra"), dict) else {}
        message = str(extra.get("user_message") or "").strip()
        if not message:
            raise ValueError("pre-LLM hook received an empty user message")
        # Every inbound Telegram turn is dispatched to the supervisor.  The
        # classification belongs in the worker so the pre-LLM hook remains a
        # bounded transport gate and never performs supervisor work inline.
        session_id = str(payload.get("session_id") or "telegram")
        clear_transform_reply(session_id)
        turn_id = str(extra.get("turn_id") or "").strip()
        conversation_history = _compact_conversation_history(
            extra.get("conversation_history")
        )
        if turn_id:
            identity = f"{session_id}\n{turn_id}"
        else:
            history_size = len(conversation_history)
            identity = f"{session_id}\n{history_size}\n{message}"
        message_id = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
        dispatch_payload = {
            "message_id": message_id,
            "message": message,
            "session_id": session_id,
            "turn_id": turn_id,
            "runtime_context": {
                "runtime": "hermes",
                "profile_id": application_context_service.profile_id_from_env(),
                "session_id": session_id,
                "turn_id": turn_id,
                "application_id": None,
                "run_id": None,
            },
            "conversation_history": conversation_history,
        }
        result = dispatch_harness_job(dispatch_payload)
        reply_text = result.get("reply_text")
        if isinstance(reply_text, str) and reply_text.strip():
            write_transform_reply(session_id, turn_id, reply_text.strip())
    except Exception as exc:  # pragma: no cover - exercised by live hook failures
        # Any failure in classification, scope resolution, persistence, or
        # serialization remains fail-closed: Hermes must not call the model.
        result = _hook_failure_result(exc, dispatch_payload)
    try:
        _emit_block(result)
    except Exception as exc:  # pragma: no cover - defensive serialization path
        _emit_block(_hook_failure_result(exc, dispatch_payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
