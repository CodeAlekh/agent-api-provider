"""Run `claude -p` in isolation and return its parsed JSON output."""

import json
import os
import subprocess
import tempfile
from pathlib import Path

from claude_local.errors import LocalAPIError

TIMEOUT_SECONDS = 300


def build_env() -> dict[str, str]:
    """Build the CLI's environment from scratch"""
    token = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")
    config_dir = os.environ.get("CLAUDE_CONFIG_DIR")
    if not token or not config_dir:
        raise LocalAPIError(500, "api_error", "Set CLAUDE_CODE_OAUTH_TOKEN and CLAUDE_CONFIG_DIR")
    config_path = Path(config_dir).expanduser().resolve()
    config_path.mkdir(parents=True, exist_ok=True)
    return {
        "PATH": os.environ["PATH"],
        "HOME": os.environ["HOME"],
        "CLAUDE_CONFIG_DIR": str(config_path),
        "CLAUDE_CODE_OAUTH_TOKEN": token,
        "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
    }


def build_args(model: str, system: str, json_schema: dict) -> list[str]:
    """The CLI command line: single turn which is isolated, with one JSON event per line."""
    args = [
        "claude", "-p",
        "--output-format", "stream-json", "--verbose",
        "--model", model,
        "--system-prompt", system or "",
        "--tools", "",
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--max-turns", "1",
    ]
    if json_schema is not None:
        args += ["--json-schema", json.dumps(json_schema)]
    return args


def parse_events(stdout: str) -> dict:
    """The final "result" event, plus the content blocks Claude wrote along the way as "assistant_blocks"."""
    events = [json.loads(line) for line in stdout.splitlines() if line.strip()]
    data = events[-1]
    data["assistant_blocks"] = [
        block
        for event in events
        if event.get("type") == "assistant"
        for block in event["message"]["content"]
    ]
    return data


def run_claude(prompt: str, model: str, system: str, json_schema: dict = None, allow_tool_attempts: bool = False) -> dict:
    """Run the CLI once in a temp dir and return its result event.

    allow_tool_attempts: if Claude tried to call a tool itself and ran out of turns,
    return the result instead of raising, so the caller can use the attempted call.
    """
    env = build_env()
    args = build_args(model, system, json_schema)
    with tempfile.TemporaryDirectory() as tmp:
        try:
            proc = subprocess.run(
                args, input=prompt, capture_output=True, text=True,
                cwd=tmp, env=env, timeout=TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            raise LocalAPIError(500, "api_error", f"claude CLI timed out after {TIMEOUT_SECONDS}s")
        except FileNotFoundError:
            raise LocalAPIError(500, "api_error", "claude CLI not found on PATH")

    try:
        data = parse_events(proc.stdout)
    except (json.JSONDecodeError, IndexError, KeyError):
        detail = proc.stderr.strip()[:500]
        raise LocalAPIError(500, "api_error", f"claude CLI returned non-JSON output (exit {proc.returncode}): {detail}")

    tried_a_tool = any(block.get("type") == "tool_use" for block in data["assistant_blocks"])
    if allow_tool_attempts and data.get("subtype") == "error_max_turns" and tried_a_tool:
        return data
    if data.get("is_error"):
        status = data.get("api_error_status") or 500
        error_type = data.get("api_error_type") or "api_error"
        detail = f"{data.get('subtype')}: {'; '.join(data.get('errors') or [])}"
        raise LocalAPIError(status, error_type, data.get("result") or f"claude CLI reported an error ({detail})")
    if proc.returncode != 0:
        raise LocalAPIError(500, "api_error", f"claude CLI exited with code {proc.returncode}: {proc.stderr.strip()[:500]}")
    return data
