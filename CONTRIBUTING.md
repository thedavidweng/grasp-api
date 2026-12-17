# Contributing

## Setup

```sh
mise trust
mise install
mise run gate
```

The gate must pass before you submit a change. It checks agent-entrypoint conventions, repository hygiene, OpenAPI structure and references, and the public-record privacy scrub.

## Specification changes

Edit `openapi/openapi.yaml` deliberately and keep `x-grasp-verification` accurate:

- Use `live` only for endpoints verified with a real read-only API call.
- Use `static` for endpoints inferred from frontend bundles.
- Keep statically inferred parameters marked with `x-grasp-inferred`.
- Prefer reusable schemas in `components.schemas` over duplicated inline shapes.

Useful local validation:

```sh
python3 scripts/validate-openapi.py
npx --yes @redocly/cli lint openapi/openapi.yaml
```

## Public-record rule

This repository is public. Do not commit tenant names or database names, customer or employee data, real voucher examples from a tenant, referral or agent codes, browser identifiers, tokens, object-storage keys, machine-specific paths, or local usernames. Use placeholders such as `example_db` and generic example values.
