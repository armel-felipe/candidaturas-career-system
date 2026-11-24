# Single-Bot Direct Runtime Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Keep only `vagas_bot_01` connected to the project root with direct write access and remove the Harness/cellular gateway path from its live profile.

**Architecture:** Both Compose entrypoints will declare one service, `vagas_bot_01`, with `/opt/agent-projects/candidaturas` mounted directly at `/workspace/candidaturas:rw`; per-bot workspace overlays and the `vagas_bot_02` service will be removed. The bot01 Hermes profile will run the ordinary gateway without the Harness shell hook or deterministic output plugin, while the host project remains the source of truth.

**Tech Stack:** Docker Compose, Hermes profile YAML, POSIX ownership/mode checks, Python unit tests, project runtime verifier.

**Spec:** User request in the 2026-09-06 session; project governance in `AGENTS.md`, `.agents/skills/career-system/SKILL.md`, and `docs/roadmap.md`.

**Roadmap ID:** `RUNTIME-031`

## Global Constraints

- Preserve `hermes/vagas_bot_02/` data; disconnect the service without deleting its profile or history.
- Do not delete or reset candidature history, SQLite, outputs, or inbox data.
- Do not expose or print secret values from `.env`, profile `.env`, or Docker environment.
- Validate the effective Compose mounts and a real non-root write probe inside `hermes-vagas-bot-01`.
- Record the architecture change and its verification evidence in `docs/roadmap.md`.

### Task 1: Change the declared runtime topology

**Files:**
- Modify: `compose.yaml`
- Modify: `app/deploy/hermes/compose.yaml`
- Modify: `tests/test_runtime_mounts.py`
- Modify: `src/career/services/runtime_verifier.py`

**Interfaces:**
- Compose exposes only `vagas_bot_01` and mounts the canonical project root as `rw`.
- `verify_runtime()` checks the single-bot direct-root contract rather than the retired two-bot overlay contract.

- [x] Replace both Compose service maps with one `vagas_bot_01` service and remove its control-plane/state/inbox/output/env overlay mounts.
- [x] Update the mount tests and strict verifier to require the direct writable root and reject `vagas_bot_02`, read-only root mounts, and per-bot overlays.
- [x] Run the focused mount/verifier tests and `docker compose config` for both Compose files.

### Task 2: Disable the cellular/Harness path in bot01

**Files:**
- Modify: `hermes/vagas_bot_01/config.yaml`
- Modify: `AGENTS.md`
- Modify: `.agents/skills/career-system/SKILL.md`

**Interfaces:**
- The live bot01 profile has no `pre_llm_call` Harness hook, no `career-harness-output` plugin, and no auto-accept hook environment variable.
- The project instructions contain an explicit direct-single-bot runtime override for bot01.

- [x] Preserve a rollback copy of the current bot01 profile config, then remove the Harness hook/plugin from the profile.
- [x] Add the direct runtime override to the two canonical instruction files so bot01 does not select cellular commands or bot02.
- [x] Verify YAML parsing and absence of the live Harness hook/plugin markers.

### Task 3: Restore host write access and cut over the live container

**Files:**
- Runtime state only: ownership/modes under `/opt/agent-projects/candidaturas`, Docker containers.
- Modify: `docs/roadmap.md`

**Interfaces:**
- UID/GID `10000:10000` can traverse and write the directly mounted project tree.
- `hermes-vagas-bot-02` is stopped/removed; `hermes-vagas-bot-01` is recreated from the new single-service Compose definition.

- [x] Stop and remove the existing bot02 service without deleting its profile directory.
- [x] Apply write permissions to the operational project tree for UID/GID `10000:10000` while preserving secret file modes; keep the project root `root:10000`/`775` and `.git` root-owned for Git safety.
- [x] Recreate only bot01 and verify it is running with the direct `rw` mount.
- [x] Run a temporary non-root write probe in the mounted project and remove only that probe file.
- [x] Record the completed change, preserved bot02 profile, and command evidence in the roadmap.

### Task 4: Final verification

- [x] Run `pytest -q tests/test_runtime_mounts.py tests/test_runtime_verifier.py` (`19 passed`).
- [x] Run `npm run validate:structure` and `npm run runtime:verify -- --strict` (both passed; verifier blockers `[]`).
- [x] Run `git diff --check` and inspect the final service list, mounts, profile markers, and container status.
