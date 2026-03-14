# claude-env

Declarative environment manager for [Claude Code](https://docs.anthropic.com/en/docs/claude-code). Define your MCP servers, settings, slash commands, and memory in a single YAML file, store secrets in macOS Keychain, and converge any Mac to your declared setup with one command.

## Problem

Claude Code stores its configuration across several locations:

- `~/.claude/settings.json` — editor settings, plugins, env vars
- `~/.mcp.json` — MCP server definitions (often with plaintext API tokens)
- `~/.claude/commands/` — slash command files
- `~/.claude/projects/<path>/memory/` — per-project memory files

There's no way to declare this setup, reproduce it on another machine, or avoid committing secrets to dotfiles repos.

## Solution

```yaml
# ~/.claude-env.yaml
version: 1

settings:
  effortLevel: high
  env:
    MCP_TIMEOUT: "60000"

mcp_servers:
  trello:
    install: { method: pipx, package: mcp-trello }
    command: "~/.local/bin/mcp-trello"
    env:
      TRELLO_API_KEY: "${{ secrets.TRELLO_API_KEY }}"
      TRELLO_TOKEN: "${{ secrets.TRELLO_TOKEN }}"

secrets:
  - name: TRELLO_API_KEY
  - name: TRELLO_TOKEN
```

```
$ claude-env apply
Host: Joshuas-Air
Settings: ✓ up to date
MCP Servers: ✓ up to date
Commands: ✓ up to date
Memory: ✓ up to date

Done ✓
```

## Install

```bash
pipx install claude-env
```

Or for development:

```bash
git clone https://github.com/joshuabhill/claude-env.git
cd claude-env
pipx install -e .
```

## Commands

### `claude-env init`

Scans your existing `~/.claude/` and `~/.mcp.json`, generates a starter YAML config, and detects plaintext secrets that should be migrated to Keychain.

```
$ claude-env init
Generated config: /Users/you/.claude-env.yaml
Hostname: My-MacBook

Detected 3 secret(s) — run 'claude-env secrets import' to migrate to Keychain.
```

### `claude-env apply [--dry-run]`

Converges your system to match the config:

1. Deep-merges `settings.json` (preserves keys Claude Code may add)
2. Installs MCP packages (pipx/uvx/npx) and writes `.mcp.json` with resolved secrets
3. Symlinks slash commands from your source directory
4. Copies memory files (timestamp-aware, won't overwrite newer Claude-written files)

### `claude-env diff`

Shows what `apply` would change without touching anything.

### `claude-env status`

Health check — validates config, confirms secrets are in Keychain, checks packages are installed, verifies files are in sync.

```
$ claude-env status
  ✓ Config: valid (v1)
  ✓ Host: Joshuas-Air (overrides active)
  ✓ Secret TRELLO_API_KEY: ✓ in Keychain
  ✓ Secret TRELLO_TOKEN: ✓ in Keychain
  ✓ settings.json: exists
  ✓ .mcp.json: exists
  ✓ Commands source: /Users/you/claude-env-config/commands
  ✓ Package mcp-trello: installed

All checks passed ✓
```

### `claude-env secrets set|get|list|delete|import`

Manage secrets in macOS Keychain (stored under service name `claude-env`).

```bash
claude-env secrets set TRELLO_API_KEY        # prompts for value
claude-env secrets list                       # show all stored secret names
claude-env secrets import                     # migrate plaintext .mcp.json values to Keychain
```

## Config Reference

### `~/.claude-env.yaml`

```yaml
version: 1

settings:
  cleanupPeriodDays: 99999          # Claude Code setting
  effortLevel: high                  # Claude Code setting
  env:                               # → settings.json env block
    MCP_TIMEOUT: "60000"
  plugins:                           # → settings.json enabledPlugins
    swift-lsp@claude-plugins-official: true

mcp_servers:
  server-name:
    install:                         # optional: auto-install package
      method: pipx                   # pipx | uvx | npx
      package: some-mcp-server
    command: "~/.local/bin/some-mcp-server"  # ~ is expanded
    args: ["serve"]
    env:
      API_KEY: "${{ secrets.API_KEY }}"      # resolved from Keychain

commands:
  source: ~/my-config/commands/      # symlinked into ~/.claude/commands/

memory:
  - project_path: "~"               # target project (~ = global)
    source: ~/my-config/memory/global/
  - project_path: ~/Mail
    source: ~/my-config/memory/mail/

secrets:
  - name: API_KEY                    # declared for status checks

hosts:
  My-MacBook:                        # matches hostname
    # default config (all servers)
  Work-iMac:
    mcp_servers_exclude: [trello]    # skip trello on this machine
```

## Design Decisions

| Decision | Rationale |
|---|---|
| **Secrets via macOS `security` CLI** | No Python dependencies, always available, login Keychain |
| **Commands as symlinks** | Edits in source repo propagate instantly; Claude doesn't modify commands |
| **Memory as file copies** | Claude writes to memory during conversations; symlinks would dirty the source repo |
| **Settings deep-merge** | Preserves keys Claude Code may add in future versions |
| **Minimal deps (click + PyYAML)** | No pydantic, no keyring library, nothing exotic |

## Recommended Setup

Pair this tool with a separate private config repo:

```
~/claude-env/              # this repo (public) — the tool itself
~/claude-env-config/       # private repo — your personal config
  claude-env.yaml          # symlinked to ~/.claude-env.yaml
  commands/                # slash command .md files
  memory/
    global/                # → ~/.claude/projects/-Users-you/memory/
    mail/                  # → ~/.claude/projects/-Users-you-Mail/memory/
```

```bash
ln -sf ~/claude-env-config/claude-env.yaml ~/.claude-env.yaml
```

## Requirements

- macOS (uses `security` CLI for Keychain)
- Python 3.10+
- Claude Code installed

## License

MIT
