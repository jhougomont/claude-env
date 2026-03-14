"""CLI entry point for claude-env."""

import json
import re
import sys
from pathlib import Path

import click
import yaml

from . import keychain
from .config import ConfigError, apply_host_overrides, get_hostname, load_config, load_json_safe
from .diff import compute_diff, format_diff
from .generators import commands, mcp, memory, settings
from .installer import check_prerequisites, install, is_installed, is_tool_available
from .paths import (
    CLAUDE_COMMANDS_DIR,
    CLAUDE_DIR,
    CLAUDE_SETTINGS,
    ENV_CONFIG,
    MCP_CONFIG,
)
from .resolver import SecretResolutionError, has_secret_refs


# ── Shared options ────────────────────────────────────────────────

class State:
    verbose: bool = False
    quiet: bool = False

pass_state = click.make_pass_decorator(State, ensure=True)


def log(state: State, msg: str) -> None:
    """Print if not quiet."""
    if not state.quiet:
        click.echo(msg)


def log_verbose(state: State, msg: str) -> None:
    """Print only in verbose mode."""
    if state.verbose:
        click.echo(msg)


@click.group()
@click.version_option()
@click.option("-v", "--verbose", is_flag=True, help="Show detailed output")
@click.option("-q", "--quiet", is_flag=True, help="Only show errors")
@click.pass_context
def main(ctx, verbose: bool, quiet: bool):
    """Declarative Claude Code environment manager."""
    ctx.ensure_object(State)
    ctx.obj.verbose = verbose
    ctx.obj.quiet = quiet
    if verbose and quiet:
        raise click.UsageError("Cannot use --verbose and --quiet together")


# ── apply ─────────────────────────────────────────────────────────

@main.command()
@click.option("--dry-run", is_flag=True, help="Show what would change without modifying anything")
@click.option("--config", "config_path", type=click.Path(exists=True), help="Config file path")
@pass_state
def apply(state: State, dry_run: bool, config_path: str | None):
    """Converge system to match config."""
    path = Path(config_path) if config_path else None

    try:
        config = load_config(path)
    except (FileNotFoundError, ConfigError) as e:
        click.echo(f"Error: {e}", err=True)
        if isinstance(e, FileNotFoundError):
            click.echo("Run 'claude-env init' to create a config file.", err=True)
        sys.exit(1)

    config = apply_host_overrides(config)
    hostname = get_hostname()
    log(state, f"Host: {hostname}")

    # Show config warnings
    for w in getattr(config, "_warnings", []):
        click.echo(f"Warning: {w}", err=True)

    if dry_run:
        log(state, "Dry run — no changes will be made.\n")

    errors = []
    verb = "Would update" if dry_run else "Updated"

    # Settings
    try:
        result = settings.generate(config.settings, dry_run=dry_run)
        if result["changed"]:
            log(state, f"{verb} settings.json")
            log_verbose(state, f"  {result.get('wrote', 'see diff for details')}")
        else:
            log(state, "Settings: up to date")
    except Exception as e:
        errors.append(f"Settings: {e}")
        click.echo(f"Settings: ERROR - {e}", err=True)

    # MCP Servers
    try:
        result = mcp.generate(config.mcp_servers, dry_run=dry_run)
        for msg in result.get("installs", []):
            log(state, f"  {msg}")
        if result["changed"]:
            log(state, f"{verb} .mcp.json")
        else:
            log(state, "MCP Servers: up to date")
    except SecretResolutionError as e:
        errors.append(str(e))
        click.echo(f"MCP Servers: ERROR - {e}", err=True)
    except Exception as e:
        errors.append(f"MCP: {e}")
        click.echo(f"MCP Servers: ERROR - {e}", err=True)

    # Commands
    try:
        result = commands.generate(config.commands_source, dry_run=dry_run)
        if result["changed"]:
            for change in result.get("changes", []):
                log_verbose(state, f"  {change}")
            log(state, f"{verb} commands ({len(result.get('changes', []))} file(s))")
        elif "skipped" in result:
            log_verbose(state, f"Commands: skipped ({result['skipped']})")
        elif "error" in result:
            click.echo(f"Commands: {result['error']}", err=True)
        else:
            log(state, "Commands: up to date")
    except Exception as e:
        errors.append(f"Commands: {e}")
        click.echo(f"Commands: ERROR - {e}", err=True)

    # Memory
    try:
        result = memory.generate(config.memory_sources, dry_run=dry_run)
        if result["changed"]:
            for change in result.get("changes", []):
                log_verbose(state, f"  {change}")
            log(state, f"{verb} memory ({len(result.get('changes', []))} file(s))")
        elif "skipped" in result:
            log_verbose(state, f"Memory: skipped ({result['skipped']})")
        else:
            log(state, "Memory: up to date")
        for w in result.get("warnings", []):
            click.echo(f"  Warning: {w}", err=True)
    except Exception as e:
        errors.append(f"Memory: {e}")
        click.echo(f"Memory: ERROR - {e}", err=True)

    if errors:
        click.echo(f"\n{len(errors)} error(s) occurred.", err=True)
        sys.exit(1)
    elif not dry_run:
        log(state, "\nDone.")


# ── diff ──────────────────────────────────────────────────────────

@main.command()
@click.option("--config", "config_path", type=click.Path(exists=True), help="Config file path")
@pass_state
def diff(state: State, config_path: str | None):
    """Show what apply would change."""
    path = Path(config_path) if config_path else None
    try:
        results = compute_diff(path)
    except (FileNotFoundError, ConfigError) as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)

    click.echo(format_diff(results))


# ── status ────────────────────────────────────────────────────────

@main.command()
@click.option("--config", "config_path", type=click.Path(exists=True), help="Config file path")
@pass_state
def status(state: State, config_path: str | None):
    """Health check: config valid, secrets present, packages installed, files in sync."""
    path = Path(config_path) if config_path else None
    issues: list[str] = []
    ok: list[str] = []

    # Config
    try:
        config = load_config(path)
        config = apply_host_overrides(config)
        ok.append(f"Config: valid (v{config.version})")
    except (FileNotFoundError, ConfigError) as e:
        click.echo(f"Config: INVALID - {e}", err=True)
        sys.exit(1)

    # Config warnings
    for w in getattr(config, "_warnings", []):
        issues.append(f"Config warning: {w}")

    # Host
    hostname = get_hostname()
    host_match = any(h.lower() == hostname.lower() for h in config.hosts)
    if host_match:
        ok.append(f"Host: {hostname} (overrides active)")
    else:
        ok.append(f"Host: {hostname}")

    # Secrets
    for secret in config.secrets:
        val = keychain.get_secret(secret.name)
        if val:
            ok.append(f"Secret {secret.name}: in Keychain")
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
        # Check for plaintext secrets in the config YAML (not the generated .mcp.json)
        for name, server in config.mcp_servers.items():
            for env_key, env_val in server.env.items():
                if not has_secret_refs(env_val) and _looks_like_secret(env_key, env_val):
                    issues.append(
                        f"MCP {name}.{env_key}: appears to be a plaintext secret in config"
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

    # Prerequisites (pipx, npx, uvx)
    prereq_warnings = check_prerequisites(config.mcp_servers)
    for w in prereq_warnings:
        issues.append(w)

    # Packages — check all install methods
    for name, server in config.mcp_servers.items():
        if server.install:
            if is_installed(server.install.method, server.install.package):
                ok.append(f"Package {server.install.package}: installed ({server.install.method})")
            else:
                issues.append(f"Package {server.install.package}: NOT installed ({server.install.method})")

    # Print results
    for line in ok:
        click.echo(f"  + {line}")
    for line in issues:
        click.echo(f"  ! {line}")

    if issues:
        click.echo(f"\n{len(issues)} issue(s) found.")
        sys.exit(1)
    else:
        click.echo("\nAll checks passed.")


# ── secrets ───────────────────────────────────────────────────────

@main.group()
def secrets():
    """Manage secrets in the system keychain."""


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
@click.option("--config", "config_path", type=click.Path(exists=True), help="Config file to read declared secret names from")
def secrets_list(config_path: str | None):
    """List all claude-env secrets in the Keychain."""
    # If we have a config, use declared names for reliable probing
    known_names = None
    if config_path:
        try:
            config = load_config(Path(config_path))
            known_names = [s.name for s in config.secrets]
        except Exception:
            pass
    else:
        try:
            config = load_config()
            known_names = [s.name for s in config.secrets]
        except Exception:
            pass

    names = keychain.list_secrets(known_names)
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
    """Scan current .mcp.json for plaintext secrets and migrate to Keychain.

    Works two ways:
    1. With a config file: matches ${{ secrets.X }} references to plaintext values in .mcp.json
    2. Without a config file: uses heuristics to detect likely secrets in .mcp.json env vars
    """
    if not MCP_CONFIG.exists():
        click.echo("No .mcp.json found.", err=True)
        sys.exit(1)

    try:
        mcp_data = load_json_safe(MCP_CONFIG)
    except ConfigError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)

    # Try loading config
    path = Path(config_path) if config_path else None
    try:
        config = load_config(path)
    except (FileNotFoundError, ConfigError):
        config = None

    found: list[tuple[str, str, str, str]] = []  # (server, env_key, secret_name, value)
    current_servers = mcp_data.get("mcpServers", {})

    if config:
        # Mode 1: config-guided — match secret references to current plaintext
        for name, server in config.mcp_servers.items():
            for env_key, env_val in server.env.items():
                match = re.search(r"\$\{\{\s*secrets\.(\w+)\s*\}\}", env_val)
                if match:
                    secret_name = match.group(1)
                    if name in current_servers:
                        current_env = current_servers[name].get("env", {})
                        if env_key in current_env:
                            plaintext = current_env[env_key]
                            if not has_secret_refs(plaintext):
                                found.append((name, env_key, secret_name, plaintext))
    else:
        # Mode 2: heuristic — detect likely secrets in .mcp.json
        for name, spec in current_servers.items():
            for env_key, env_val in spec.get("env", {}).items():
                if _looks_like_secret(env_key, env_val):
                    # Use the env key name as the secret name
                    found.append((name, env_key, env_key, env_val))

    if not found:
        click.echo("No plaintext secrets found to import.")
        return

    click.echo(f"Found {len(found)} plaintext secret(s) to migrate:\n")
    for server, env_key, secret_name, value in found:
        preview = value[:4] + "..." + value[-4:] if len(value) > 12 else "****"
        click.echo(f"  {server}.{env_key} -> Keychain:{secret_name} ({preview})")

    if not click.confirm("\nMigrate these to Keychain?"):
        return

    for server, env_key, secret_name, value in found:
        keychain.set_secret(secret_name, value)
        click.echo(f"  Stored: {secret_name}")

    click.echo(f"\nDone. Run 'claude-env apply' to regenerate .mcp.json with secret references.")


# ── init ──────────────────────────────────────────────────────────

@main.command()
@click.option("--output", "-o", default=str(ENV_CONFIG), help="Output path for generated config")
@pass_state
def init(state: State, output: str):
    """Scan existing ~/.claude/ + ~/.mcp.json and generate starter YAML config."""
    config: dict = {"version": 1}

    # Scan settings
    if CLAUDE_SETTINGS.exists():
        try:
            current_settings = load_json_safe(CLAUDE_SETTINGS)
        except ConfigError as e:
            click.echo(f"Warning: {e}", err=True)
            current_settings = {}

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
        try:
            mcp_data = load_json_safe(MCP_CONFIG)
        except ConfigError as e:
            click.echo(f"Warning: {e}", err=True)
            mcp_data = {}

        servers = mcp_data.get("mcpServers", {})
        if servers:
            mcp_yaml: dict = {}
            detected_secrets: list[dict] = []

            for name, spec in servers.items():
                server_entry: dict = {"command": spec.get("command", "")}
                if "args" in spec:
                    server_entry["args"] = spec["args"]

                if "env" in spec:
                    env_entry: dict = {}
                    for env_key, env_val in spec["env"].items():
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
                seen = set()
                unique = []
                for s in detected_secrets:
                    if s["name"] not in seen:
                        seen.add(s["name"])
                        unique.append(s)
                config["secrets"] = unique

    # Scan commands
    if CLAUDE_COMMANDS_DIR.exists():
        cmd_files = [f for f in CLAUDE_COMMANDS_DIR.iterdir() if f.is_file() or f.is_symlink()]
        if cmd_files:
            link_targets = []
            for f in cmd_files:
                if f.is_symlink():
                    try:
                        link_targets.append(f.resolve().parent)
                    except OSError:
                        pass

            if link_targets and len(set(link_targets)) == 1:
                config["commands"] = {"source": str(link_targets[0])}
            else:
                config["commands"] = {
                    "source": "# TODO: set to your commands directory",
                    "_note": f"Found {len(cmd_files)} command file(s)",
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

    log(state, f"Generated config: {output_path}")
    log(state, f"Hostname: {hostname}")

    if config.get("secrets"):
        log(state, f"\nDetected {len(config['secrets'])} secret(s) — run 'claude-env secrets import' to migrate to Keychain.")


# ── Helpers ───────────────────────────────────────────────────────

def _looks_like_secret(key: str, value: str) -> bool:
    """Heuristic: does this env var look like a secret?"""
    secret_keywords = {"token", "key", "secret", "password", "api_key", "api_token", "apikey", "credential"}
    key_lower = key.lower()
    if any(kw in key_lower for kw in secret_keywords):
        return True
    # Long values with base64/token-like characters
    if len(value) > 20 and re.match(r"^[A-Za-z0-9_=+/\-]+$", value):
        return True
    return False
