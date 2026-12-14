"""Site settings that stay out of git: secrets.toml next to props.toml.

secrets.toml is gitignored; secrets.example.toml is the committed template.
Copy it, fill it in, chmod 600. Point XMAS_SECRETS at another file to use
that instead (e.g. /etc/py-xmas/secrets.toml for a systemd service).

A table here is merged over the same table in props.toml, key by key, so
props.toml can hold the shareable part (MQTT topics) and this file the
private part (broker, username, password). Credentials are refused in
props.toml so they can't slip back into git.
"""
import os, tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent   # the repo root
PRIVATE = {"username", "password", "token", "api_key"}  # never in props.toml


def path():
    return Path(os.environ.get("XMAS_SECRETS") or HERE / "secrets.toml")


def load():
    """secrets.toml as a dict; {} if there is none."""
    p = path()
    if not p.exists():
        if os.environ.get("XMAS_SECRETS"):
            raise SystemExit(f"XMAS_SECRETS={p}: no such file")
        return {}
    with open(p, "rb") as f:
        try:
            return tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            raise SystemExit(f"{p}: {e}")


def table(name, public):
    """props.toml's [name] table (public, may be None) merged with secrets.toml's.
    None if neither file has it."""
    leaked = PRIVATE & set(public or {})
    if leaked:
        raise SystemExit(f"props.toml [{name}] has {', '.join(sorted(leaked))}: "
                         f"move it to [{name}] in {path().name} (gitignored), "
                         f"see secrets.example.toml")
    private = load().get(name)
    if public is None and private is None:
        return None
    return {**(public or {}), **(private or {})}
