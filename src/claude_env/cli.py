"""CLI entry point for claude-env."""

import json
import re
import sys
from pathlib import Path

import click
import yaml

from . import keychain
from .config import apply_host_overrides, get_hostname, load_config
from .diff import compute_diff, format_diff
from .generators import commands, mcp, memory, settings
from .installer import install
from .paths import (
    CLAUDE_COMMANDS_DIR,
    CLAUDE_DIR,
    CLAUDE_SETTINGS,
    ENV_CONFIG,
    MCP_CONFIG,
)
from .resolver import has_secret_refs


@click.group()
@click.version_option()
def main():
    """Declarative Claude Code environment manager."""


# ── apply ─────────────────────────────────────────────────────────

@main.command()
@click.option("--dry-run", is_flag=True, help="Show what would change without modifying anything")
@click.option("--config", "config_path", type=click.Path(exists=True), help="Config file path")
def apply(dry_run: bool, config_path: str | None):
    """Converge system to match config."""
    path = Path(config_path) if config_path else None

    try:
        config = load_config(path)
    except FileNotFoundError as e:
        click.echo(f"Error: {e}", err=True)
        click.echo("Run 'claude-env init' to create a config file.", err=True)
        sys.exit(1)

    config = apply_host_overrides(config)
    hostname = get_hostname()
    click.echo(f"Host: {hostname}")

    if dry_run:
        click.echo("Dry run — no changes will be made.\n")

    errors = []

    # Settings
    try:
        result = settings.generate(config.settings, dry_run=dry_run)
        if result["changed"]:
            click.echo(f"{'Would update' if dry_run else 'Updated'} settings.json")
        else:
            click.echo("Settings: ✓ up to date")
    except Exception as e:
        errors.append(f"Settings: {e}")
        click.echo(f"Settings: ERROR — {e}", err=True)

    # MCP Servers
    try:
        result = mcp.generate(config.mcp_servers, dry_run=dry_run)
        for msg in result.get("installs", []):
            click.echo(f"  {msg}")
        if result["changed"]:
            click.echo(f"{'Would update' if dry_run else 'Updated'} .mcp.json")
        else:
            click.echo("MCP Servers: ✓ up to date")
    except ValueError as e:
        # Missing secrets
        errors.append(f"MCP: {e}")
        click.echo(f"MCP Servers: ERROR — {e}", err=True)
    except Exception as e:
        errors.append(f"MCP: {e}")
        click.echo(f"MCP Servers: ERROR — {e}", err=True)

    # Commands
    try:
        result = commands.generate(config.commands_source, dry_run=dry_run)
        if result["changed"]:
            for change in result.get("changes", []):
                click.echo(f"  {change}")
            click.echo(f"{'Would update' if dry_run else 'Updated'} commands")
        elif "skipped" in result:
            click.echo(f"Commands: skipped ({result['skipped']})")
        else:
            click.echo("Commands: ✓ up to date")
    except Exception as e:
        errors.append(f"Commands: {e}")
        click.echo(f"Commands: ERROR — {e}", err=True)

    # Memory
    try:
        result = memory.generate(config.memory_sources, dry_run=dry_run)
        if result["changed"]:
            for change in result.get("changes", []):
                click.echo(f"  {change}")
            click.echo(f"{'Would update' if dry_run else 'Updated'} memory")
        elif "skipped" in result:
            click.echo(f"Memory: skipped ({result['skipped']})")
        else:
            click.echo("Memory: ✓ up to date")
    except Exception as e:
        errors.append(f"Memory: {e}")
        click.echo(f"Memory: ERROR — {e}", err=True)

    if errors:
        click.echo(f"\n{len(errors)} error(s) occurred.", err=True)
        sys.exit(1)
    elif not dry_run:
        click.echo("\nDone ✓")


# ── diff ──────────────────────────────────────────────────────────

@main.command()
@click.option("--config", "config_path", type=click.Path(exists=True), help="Config file path")
def diff(config_path: str | None):
    """Show what apply would change."""
    path = Path(config_path) if config_path else None
    try:
        results = compute_diff(path)
    except FileNotFoundError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)

    click.echo(format_diff(results))


# ── status ────────────────────────────────────────────────────────

@main.command()
@click.option("--config", "config_path", type=click.Path(exists=True), help="Config file path")
def status(config_path: str | None):
    """Health check: config valid, secrets present, packages installed, files in sync."""
    path = Path(config_path) if config_path else None
    issues: list[str] = []
    ok: list[str] = []

    # Config
    try:
        config = load_config(path)
        config = apply_host_overrides(config)
        ok.append(f"Config: valid (v{config.version})")
    except Exception as e:
        click.echo(f"Config: INVALID — {e}", err=True)
        sys.exit(1)

    # Host
    hostname = get_hostname()
    if hostname in config.hosts:
        ok.append(f"Host: {hostname} (overrides active)")
    else:
        ok.append(f"Host: {hostname}")

    # Secrets
    for secret in config.secrets:
        val = keychain.get_secret(secret.name)
        if val:
            ok.append(f"Secret {secret.name}: ✓ in Keychain")
        else:
            issues.append(f"Secret {secret.name}: MISSING from Keychain")

    # Settings
    if CLAUDE_SETTINGS.exists():
        ok.append("settings.json: exists")
    else:
        issues.append("settings.json: missing")

    # MCP config
    if MCP_CONFIG.exists():
        ok.append(".mcp.json: exists")
        # Check for plaintext secrets
        with open(MCP_CONFIG) as f:
            mcp_text = f.read()
        # Look for values that look like API tokens (long alphanumeric strings)
        # but aren't secret references
        for name, server in config.mcp_servers.items():
            for env_key, env_val in server.env.items():
                if has_secret_refs(env_val):
                    # Good — using secret reference
                    pass
                elif len(env_val) > 20 and env_val.isalnum():
                    issues.append(
                        f"MCP {name}.{env_key}: appears to be a plaintext secret"
                    )
    else:
        issues.append(".mcp.json: missing")

    # Commands
    if config.commands_source:
        source_dir = Path(config.commands_source).expanduser()
        if source_dir.is_dir():
            ok.append(f"Commands source: {source_dir}")
        else:
            issues.append(f"Commands source not found: {source_dir}")

    # Packages
    for name, server in config.mcp_servers.items():
        if server.install and server.install.method == "pipx":
            from .installer import is_installed
            if is_installed("pipx", server.install.package):
                ok.append(f"Package {server.install.package}: installed")
            else:
                issues.append(f"Package {server.install.package}: NOT installed")

    # Print results
    for line in ok:
        click.echo(f"  ✓ {line}")
    for line in issues:
        click.echo(f"  ✗ {line}")

    if issues:
        click.echo(f"\n{len(issues)} issue(s) found.")
        sys.exit(1)
    else:
        click.echo("\nAll checks passed ✓")


# ── secrets ───────────────────────────────────────────────────────

@main.group()
def secrets():
    """Manage macOS Keychain secrets."""


@secrets.command("set")
@click.argument("name")
@click.option("--value", prompt=True, hide_input=True, confirmation_prompt=True,
              help="Secret value (will prompt if not provided)")
def secrets_set(name: str, value: str):
    """Store a secret in the Keychain."""
    keychain.set_secret(name, value)
    click.echo(f"Stored secret: {name}")


@secrets.command("get")
@click.argument("name")
def secrets_get(name: str):
    """Retrieve a secret from the Keychain (prints to stdout)."""
    value = keychain.get_secret(name)
    if value is None:
        click.echo(f"Secret not found: {name}", err=True)
        sys.exit(1)
    click.echo(value)


@secrets.command("list")
def secrets_list():
    """List all claude-env secrets in the Keychain."""
    names = keychain.list_secrets()
    if not names:
        click.echo("No secrets stored.")
        return
    for name in names:
        click.echo(f"  {name}")


@secrets.command("delete")
@click.argument("name")
def secrets_delete(name: str):
    """Delete a secret from the Keychain."""
    if keychain.delete_secret(name):
        click.echo(f"Deleted: {name}")
    else:
        click.echo(f"Not found: {name}", err=True)


@secrets.command("import")
@click.option("--config", "config_path", type=click.Path(exists=True), help="Config file path")
def secrets_import(config_path: str | None):
    """Scan current .mcp.json for plaintext secrets and migrate to Keychain."""
    if not MCP_CONFIG.exists():
        click.echo("No .mcp.json found.", err=True)
        sys.exit(1)

    with open(MCP_CONFIG) as f:
        mcp_data = json.load(f)

    # Load config to know which env vars should be secrets
    path = Path(config_path) if config_path else None
    try:
        config = load_config(path)
    except FileNotFoundError:
        config = None

    # Build set of secret names from config
    secret_names = set()
    if config:
        secret_names = {s.name for s in config.secrets}

    # Scan MCP env vars for values that look like they should be secrets
    found: list[tuple[str, str, str, str]] = []  # (server, env_key, secret_name, value)

    if config:
        for name, server in config.mcp_servers.items():
            for env_key, env_val in server.env.items():
                match = re.search(r"\$\{\{\s*secrets\.(\w+)\s*\}\}", env_val)
                if match:
                    secret_name = match.group(1)
                    # Look for the current plaintext value
                    current_servers = mcp_data.get("mcpServers", {})
                    if name in current_servers:
                        current_env = current_servers[name].get("env", {})
                        if env_key in current_env:
                            plaintext = current_env[env_key]
                            if not has_secret_refs(plaintext):
                                found.append((name, env_key, secret_name, plaintext))

    if not found:
        click.echo("No plaintext secrets found to import.")
        return

    click.echo(f"Found {len(found)} plaintext secret(s) to migrate:\n")
    for server, env_key, secret_name, value in found:
        preview = value[:8] + "..." if len(value) > 11 else value
        click.echo(f"  {server}.{env_key} → Keychain:{secret_name} ({preview})")

    if not click.confirm("\nMigrate these to Keychain?"):
        return

    for server, env_key, secret_name, value in found:
        keychain.set_secret(secret_name, value)
        click.echo(f"  Stored: {secret_name}")

    click.echo(f"\nDone. Run 'claude-env apply' to regenerate .mcp.json with secret references.")


# ── init ──────────────────────────────────────────────────────────

@main.command()
@click.option("--output", "-o", default=str(ENV_CONFIG), help="Output path for generated config")
def init(output: str):
    """Scan existing ~/.claude/ + ~/.mcp.json and generate starter YAML config."""
    config: dict = {"version": 1}

    # Scan settings
    if CLAUDE_SETTINGS.exists():
        with open(CLAUDE_SETTINGS) as f:
            current_settings = json.load(f)

        settings_yaml: dict = {}
        if "cleanupPeriodDays" in current_settings:
            settings_yaml["cleanupPeriodDays"] = current_settings["cleanupPeriodDays"]
        if "effortLevel" in current_settings:
            settings_yaml["effortLevel"] = current_settings["effortLevel"]
        if "env" in current_settings:
            settings_yaml["env"] = current_settings["env"]
        if "enabledPlugins" in current_settings:
            settings_yaml["plugins"] = current_settings["enabledPlugins"]

        if settings_yaml:
            config["settings"] = settings_yaml

    # Scan MCP servers
    if MCP_CONFIG.exists():
        with open(MCP_CONFIG) as f:
            mcp_data = json.load(f)

        servers = mcp_data.get("mcpServers", {})
        if servers:
            mcp_yaml: dict = {}
            detected_secrets: list[dict] = []

            for name, spec in servers.items():
                server_entry: dict = {"command": spec["command"]}
                if "args" in spec:
                    server_entry["args"] = spec["args"]

                if "env" in spec:
                    env_entry: dict = {}
                    for env_key, env_val in spec["env"].items():
                        # Detect likely secrets (long values, API tokens, etc.)
                        if _looks_like_secret(env_key, env_val):
                            secret_name = env_key
                            env_entry[env_key] = f"${{{{ secrets.{secret_name} }}}}"
                            detected_secrets.append({"name": secret_name})
                        else:
                            env_entry[env_key] = env_val
                    if env_entry:
                        server_entry["env"] = env_entry

                mcp_yaml[name] = server_entry

            config["mcp_servers"] = mcp_yaml

            if detected_secrets:
                # Deduplicate
                seen = set()
                unique = []
                for s in detected_secrets:
                    if s["name"] not in seen:
                        seen.add(s["name"])
                        unique.append(s)
                config["secrets"] = unique

    # Scan commands
    if CLAUDE_COMMANDS_DIR.exists():
        cmd_files = list(CLAUDE_COMMANDS_DIR.iterdir())
        if cmd_files:
            # Check if any are symlinks pointing to a common source
            link_targets = []
            for f in cmd_files:
                if f.is_symlink():
                    link_targets.append(f.resolve().parent)

            if link_targets and len(set(link_targets)) == 1:
                config["commands"] = {"source": str(link_targets[0])}
            else:
                config["commands"] = {
                    "source": "~/claude-env-config/commands/",
                    "_note": f"Found {len(cmd_files)} command file(s) — set source to your commands directory",
                }

    # Add hostname
    hostname = get_hostname()
    config["hosts"] = {hostname: None}

    # Write YAML
    output_path = Path(output).expanduser()
    yaml_str = yaml.dump(config, default_flow_style=False, sort_keys=False, allow_unicode=True)

    if output_path.exists():
        if not click.confirm(f"{output_path} already exists. Overwrite?"):
            click.echo("Aborted.")
            return

    with open(output_path, "w") as f:
        f.write(yaml_str)

    click.echo(f"Generated config: {output_path}")
    click.echo(f"Hostname: {hostname}")

    if config.get("secrets"):
        click.echo(f"\nDetected {len(config['secrets'])} secret(s) — run 'claude-env secrets import' to migrate to Keychain.")


def _looks_like_secret(key: str, value: str) -> bool:
    """Heuristic: does this env var look like a secret?"""
    secret_keywords = {"token", "key", "secret", "password", "api_key", "api_token", "apikey"}
    key_lower = key.lower()
    if any(kw in key_lower for kw in secret_keywords):
        return True
    # Long alphanumeric values are suspicious
    if len(value) > 20 and re.match(r"^[A-Za-z0-9_=+/-]+$", value):
        return True
    return False
