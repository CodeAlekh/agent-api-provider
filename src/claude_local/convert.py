"""Convert between the Messages API's JSON and the CLI's prompt/flags/JSON."""

import json
import uuid

from claude_local.errors import LocalAPIError, bad_request

USAGE_FIELDS = ["input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"]


def block_to_text(block: dict) -> str:
    """One content block as text; tool blocks become tags the model can read in the transcript."""
    block_type = block.get("type") if isinstance(block, dict) else None
    if block_type == "text":
        return block["text"]
    if block_type == "tool_use":
        input_json = json.dumps(block.get("input", {}))
        return f'<tool_use id="{block.get("id")}" name="{block.get("name")}">{input_json}</tool_use>'
    if block_type == "tool_result":
        error = ' is_error="true"' if block.get("is_error") else ""
        result = content_to_text(block.get("content", ""))
        return f'<tool_result tool_use_id="{block.get("tool_use_id")}"{error}>{result}</tool_result>'
    raise bad_request(f"Unsupported content block type: {block_type}")


def content_to_text(content: str | list) -> str:
    """A message's content (a string or a list of blocks) as one string."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        raise bad_request("content must be a string or a list of blocks")
    return "\n\n".join(block_to_text(block) for block in content)


def system_to_text(system: str | list | None) -> str | None:
    """The `system` field """
    if system is None:
        return None
    return content_to_text(system)


def validate_messages(messages: list) -> None:
    """Check `messages` like the API does"""
    if not isinstance(messages, list) or not messages:
        raise bad_request("messages: at least one message is required")
    for i, message in enumerate(messages):
        if not isinstance(message, dict) or message.get("role") not in ("user", "assistant"):
            raise bad_request(f"messages.{i}.role: must be 'user' or 'assistant'")
    if messages[-1]["role"] != "user":
        raise bad_request("messages: the last message must be a user message")


def messages_to_prompt(messages: list) -> str:
    """Flatten the history into one prompt"""
    turns: list[tuple[str, str]] = []
    for message in messages:
        text = content_to_text(message.get("content"))
        if turns and turns[-1][0] == message["role"]:
            role, previous = turns[-1]
            turns[-1] = (role, previous + "\n\n" + text)
        else:
            turns.append((message["role"], text))

    *history, (_, final_text) = turns
    if not history:
        return final_text
    transcript = "\n".join(f"<{role}>{text}</{role}>" for role, text in history)
    return f"<conversation>\n{transcript}\n</conversation>\n\n{final_text}"


def structured_output(cli_json: dict) -> dict:
    """The parsed JSON answer of a --json-schema run; a 500 if the CLI didn't produce one."""
    output = cli_json.get("structured_output")
    if output is None:
        raise LocalAPIError(500, "api_error", "claude CLI returned no structured output")
    return output


def cli_to_message(cli_json: dict, model: str, content: list | None = None) -> dict:
    """Build an API Message dict from the CLI's JSON output (content defaults to its text result)."""
    if content is None:
        content = [{"type": "text", "text": cli_json.get("result", "")}]
    has_tool_use = any(block["type"] == "tool_use" for block in content)
    usage = cli_json.get("usage") or {}
    return {
        "id": "msg_local_" + uuid.uuid4().hex,
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": content,
        "stop_reason": "tool_use" if has_tool_use else "end_turn",
        "stop_sequence": None,
        "usage": {name: usage.get(name) or 0 for name in USAGE_FIELDS},
    }
