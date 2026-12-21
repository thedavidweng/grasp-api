# Machine Environment: Tailnet and Secrets

How an agent discovers what machines exist and how it fetches secrets. Nothing here is machine-specific; everything is resolved at runtime.

## Tailnet (Tailscale)

All workstations and servers are on one Tailscale tailnet. Never hardcode device names or `100.x` addresses in a repository — inventory changes and `home` is public. Discover live:

```sh
tailscale status          # all devices: name, IP, OS, online/offline, exit nodes
tailscale status --json   # machine-readable, includes tags and TailscaleIPs
tailscale ping <device>   # verify reachability before SSH/rsync/docker context work
```

- Device details (roles, what runs where) live in the private `../infra` repo (server Docker Compose stacks) and `../dotfiles` repo (workstation setup). Clone on demand per `docs/repos.md` in `thedavidweng/home` if they are absent locally.
- Servers are reachable by their tailnet hostname directly (e.g. `ssh <device>`) when the local tailnet is up.

## Secrets (Bitwarden Secrets Manager, `bws`)

Secrets are never committed, never written to files in any repository, and never echoed into logs or chat. Fetch them at runtime with the `bws` CLI:

```sh
bws project list                                                # discover projects (names + IDs)
bws secret list <project-id> | jq -r '.[] | "\(.id)\t\(.key)"'  # discover secret keys without values
bws secret get <secret-id>                                      # fetch one value (JSON; parse with jq -r .value)
```

- `bws` requires `BWS_ACCESS_TOKEN`. Token provisioning, project inventory, and machine-account permissions are machine-specific and documented in the private `../dotfiles` README ("Bitwarden Secrets Manager" section) — read it first and use the token source it designates for agents. If `../dotfiles` is absent or documents no usable token, stop and ask the user; do not search the filesystem for tokens on your own.
- NEVER run raw `bws secret list`: its JSON includes `.value`, which leaks secret values into agent transcripts and logs. Always pipe listings through `jq` (or equivalent redaction) so only `.id` and `.key` are emitted.
- Prefer redacted `bws secret list` output and `bws secret get` over asking the user to paste secrets. Reference secrets by key name, never by value.
- If a needed secret does not exist yet, tell the user the exact key name and project to create; do not invent fallback storage.

## Store responsibilities (`bws` vs vault `bw`)

Two Bitwarden stores coexist; keep their roles separate:

- **`bws` (Secrets Manager)** — runtime source of truth for anything a machine, app, script, or agent reads: API keys, tokens, machine credentials, signing material. Split into projects by blast radius, with separate machine accounts per audience.
- **Vault (`bw` CLI / apps)** — human credentials: website and app logins, cards, identities, personal SSH key backups, and disaster-recovery copies of critical machine secrets.

Rules:

- Automation and agents read `bws` only; never the vault.
- A secret may exist in both stores only as a labeled backup copy; `bws` wins on conflict.
- New machine-consumed secret → `bws`. New human login → vault.
