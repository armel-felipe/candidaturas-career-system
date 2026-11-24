# Sync locall-llm-installer from global source

## Roadmap

`SKILL-006` in `docs/roadmap.md`.

## Source and scope

- Upstream: `https://github.com/armel-felipe/skill-opencode-ollama-locall-llm-installer`
- Source commit observed on `main`: `3cef054d88a8ee7c052b4f61d14bdd37c4486a54`
- Canonical destination: `.agents/skills/locall-llm-installer/`
- Sync the upstream `SKILL.md`, `README.md`, `scripts/sync_ollama_models.py`,
  and `tests/test_sync_models.py`; retain the skill name and canonical
  `.agents/skills` location.

## Verification

- Run the upstream unittest suite from the canonical local skill.
- Run `npm run validate:structure`; the synced skill must not reintroduce the
  forbidden `.opencode/skills` project path.
- Check the scoped diff against the observed upstream source.
- Do not publish upstream changes; this request is to update the local
  canonical copy from GitHub.
