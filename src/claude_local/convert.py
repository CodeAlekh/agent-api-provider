"""Convert between the Messages API's JSON and the CLI's prompt/flags/JSON."""

import uuid

from claude_local.errors import LocalAPIError

USAGE_FIELDS = ["input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"]


def content_to_text(content: str | list) -> str:
    """A message's content (a string or a list of text blocks) as one string."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        raise LocalAPIError(400, "invalid_request_error", "content must be a string or a list of blocks")
    texts = []
    for block in content:
        block_type = block.get("type") if isinstance(block, dict) else None
        if block_type != "text":
            raise LocalAPIError(400, "invalid_request_error", f"Unsupported content block type: {block_type}")
        texts.append(block["text"])
    return "\n\n".join(texts)


def system_to_text(system: str | list | None) -> str | None:
    """The `system` field """
    if system is None:
        return None
    return content_to_text(system)


def cli_to_message(cli_json: dict, model: str) -> dict:
    """Build an API Message dict from the CLI's JSON output."""
    usage = cli_json.get("usage") or {}
    return {
        "id": "msg_local_" + uuid.uuid4().hex,
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": [{"type": "text", "text": cli_json.get("result", "")}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {name: usage.get(name) or 0 for name in USAGE_FIELDS},
    }
