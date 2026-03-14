# claude-env

Declarative environment manager for [Claude Code](https://docs.anthropic.com/en/docs/claude-code). Define your MCP servers, settings, slash commands, and memory in a single YAML file, store secrets in your system keychain, and converge any machine to your declared setup with one command.

## Problem

Claude Code stores its configuration across several locations:

- `~/.claude/settings.json` -- editor settings, plugins, env vars
- `~/.mcp.json` -- MCP server definitions (often with plaintext API tokens)
- `~/.claude/commands/` -- slash command files
- `~/.claude/projects/<path>/memory/` -- per-project memory files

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
Host: My-MacBook
Settings: up to date
MCP Servers: up to date
Commands: up to date
Memory: up to date

Done.
```

## Install

```bash
pipx install claude-env
```

Or for development:

```bash
git clone https://github.com/jhougomont/claude-env.git
cd claude-env
pipx install -e .
```

## Quick Start

```bash
# 1. Scan your existing setup and generate a starter config
claude-env init

# 2. Migrate plaintext secrets from .mcp.json to your system keychain
claude-env secrets import

# 3. Preview what would change
claude-env diff

# 4. Apply
claude-env apply
```

## Commands

### `claude-env init`

Scans your existing `~/.claude/` and `~/.mcp.json`, generates a starter YAML config, and detects plaintext secrets that should be migrated to the keychain.

```
$ claude-env init
Generated config: /Users/you/.claude-env.yaml
Hostname: My-MacBook

Detected 3 secret(s) -- run 'claude-env secrets import' to migrate to Keychain.
```

### `claude-env apply [--dry-run]`

Converges your system to match the config:

1. Deep-merges `settings.json` (preserves keys Claude Code may add)
2. Installs MCP packages (pipx/uvx/npx) and writes `.mcp.json` with resolved secrets
3. Symlinks slash commands from your source directory
4. Copies memory files (timestamp-aware -- won't overwrite newer Claude-written files)

All file writes are atomic (write to temp, then rename).

### `claude-env diff`

Shows what `apply` would change without touching anything, including a summary count.

### `claude-env status`

Health check -- validates config, confirms secrets are in keychain, checks all prerequisites (pipx, npx, uvx) are available, verifies packages are installed and files are in sync.

```
$ claude-env status
  + Config: valid (v1)
  + Host: My-MacBook (overrides active)
  + Secret TRELLO_API_KEY: in Keychain
  + Secret TRELLO_TOKEN: in Keychain
  + settings.json: exists
  + .mcp.json: exists
  + Commands source: /Users/you/claude-env-config/commands
  + Package mcp-trello: installed (pipx)

All checks passed.
```

### `claude-env secrets set|get|list|delete|import`

Manage secrets in your system keychain.

```bash
claude-env secrets set TRELLO_API_KEY        # prompts for value
claude-env secrets list                       # show all stored secret names
claude-env secrets import                     # migrate plaintext .mcp.json values to keychain
```

`import` works two ways:
- **With a config file**: matches `${{ secrets.X }}` references to current plaintext values
- **Without a config file**: uses heuristics to detect likely secrets in env vars

### Global Options

```bash
claude-env -v apply    # verbose -- show per-file detail
claude-env -q apply    # quiet -- only show errors
```

## Config Reference

### `~/.claude-env.yaml`

```yaml
version: 1

settings:
  cleanupPeriodDays: 99999          # Claude Code setting
  effortLevel: high                  # low | medium | high
  env:                               # -> settings.json env block
    MCP_TIMEOUT: "60000"
  plugins:                           # -> settings.json enabledPlugins
    swift-lsp@claude-plugins-official: true

mcp_servers:
  server-name:
    install:                         # optional: auto-install package
      method: pipx                   # pipx | uvx | npx
      package: some-mcp-server
    command: "~/.local/bin/some-mcp-server"  # ~ is expanded
    args: ["serve"]
    env:
      API_KEY: "${{ secrets.API_KEY }}"      # resolved from keychain

commands:
  source: ~/my-config/commands/      # symlinked into ~/.claude/commands/

memory:
  - project_path: "~"               # target project (~ = global)
    source: ~/my-config/memory/global/
  - project_path: ~/Mail
    source: ~/my-config/memory/mail/

secrets:
  - name: API_KEY                    # declared for validation + status checks

hosts:
  My-MacBook:                        # matches hostname (case-insensitive)
    # default config (all servers)
  Work-iMac:
    mcp_servers_exclude: [trello]    # skip trello on this machine
```

## Platform Support

| Platform | Secret Backend | Status |
|---|---|---|
| macOS | Keychain (`security` CLI) | Supported |
| Linux | GNOME Keyring / KeePassXC (`secret-tool` CLI) | Supported |

On Linux, install `libsecret-tools` (Debian/Ubuntu) or `libsecret` (Fedora) and ensure a keyring daemon is running.

## Design Decisions

| Decision | Rationale |
|---|---|
| **Secrets via system keychain** | No Python dependencies, works on macOS and Linux, never in git |
| **Commands as symlinks** | Edits in source repo propagate instantly; Claude doesn't modify commands |
| **Memory as file copies** | Claude writes to memory during conversations; symlinks would dirty the source repo |
| **Settings deep-merge** | Preserves keys Claude Code may add in future versions |
| **Atomic file writes** | Write to temp file, then `os.replace()` -- no half-written configs |
| **Config validation** | Catches typos in install methods, missing commands, undeclared secrets |
| **Minimal deps (click + PyYAML)** | No pydantic, no keyring library, nothing exotic |

## Recommended Setup

Pair this tool with a separate private config repo:

```
~/claude-env/              # this repo (public) -- the tool itself
~/claude-env-config/       # private repo -- your personal config
  claude-env.yaml          # symlinked to ~/.claude-env.yaml
  commands/                # slash command .md files
  memory/
    global/                # -> ~/.claude/projects/-Users-you/memory/
    mail/                  # -> ~/.claude/projects/-Users-you-Mail/memory/
```

```bash
ln -sf ~/claude-env-config/claude-env.yaml ~/.claude-env.yaml
```

## Development

```bash
git clone https://github.com/jhougomont/claude-env.git
cd claude-env
pipx install -e .
pipx inject claude-env pytest

# Run tests
~/.local/pipx/venvs/claude-env/bin/pytest tests/ -v
```

## Requirements

- Python 3.10+
- macOS or Linux
- Claude Code installed

## License

MIT
