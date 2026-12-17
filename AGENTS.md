# grasp-api

- Canonical contract: `openapi/openapi.yaml` (OpenAPI 3.1; use `x-grasp-verification` before trusting endpoint detail).
- Domain vocabulary: `GLOSSARY.md`.
- Quality gate: `mise run gate` in `mise.toml`; it runs convention checks plus `scripts/validate-openapi.py`.
- Agent adapters: `docs/agents/`.
- Standards baseline: `thedavidweng/home` (`docs/standards.md`).
- Never commit tenant identifiers, customer data, tokens, object-storage keys, machine-specific paths, or local usernames.
