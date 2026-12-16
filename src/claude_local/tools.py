"""Emulated tool use: definitions go into the system prompt, calls come back through --json-schema."""

import json
import uuid

from claude_local.errors import LocalAPIError, bad_request

CALL_FORMAT = (
    'To call tools, put each call in "tool_calls" with the tool\'s "name" and its input as a JSON '
    'object string in "input_json" (it must match the tool\'s input_schema). Put anything you want '
    'to say in "text" (it may be empty). After calling tools, stop: the results come back in a later '
    "message as <tool_result> blocks and you continue from there. If you don't need a tool, leave "
    '"tool_calls" empty and answer in "text". Earlier calls and results in the conversation appear '
    "as <tool_use> and <tool_result> tags."
)

CHOICE_RULES = {
    "auto": "Call tools when they help; otherwise answer directly.",
    "any": "You must call at least one tool in this answer.",
    "tool": 'You must call the tool "{name}" in this answer.',
    "none": "Do not call any tools in this answer; reply with text only.",
}


def validate_tools(tools: list, tool_choice: dict) -> None:
    """Accept only custom tools (name, description, input_schema) and a known tool_choice."""
    if not isinstance(tools, list):
        raise bad_request("tools: must be a list")
    for i, tool in enumerate(tools):
        if not isinstance(tool, dict) or tool.get("type", "custom") != "custom":
            raise bad_request(f"tools.{i}: only custom tools (name, description, input_schema) are supported")
        if not isinstance(tool.get("name"), str) or not isinstance(tool.get("input_schema"), dict):
            raise bad_request(f"tools.{i}: name and input_schema are required")
    if not isinstance(tool_choice, dict) or tool_choice.get("type") not in CHOICE_RULES:
        raise bad_request("tool_choice.type: must be one of auto, any, tool, none")
    if tool_choice["type"] == "tool" and tool_choice.get("name") not in [tool["name"] for tool in tools]:
        raise bad_request("tool_choice.name: must be the name of one of the tools")


def tools_system_prompt(tools: list, tool_choice: dict, system: str | None) -> str:
    """The tool definitions and calling rules as text, followed by the client's own system prompt."""
    definitions = [
        {"name": tool["name"], "description": tool.get("description", ""), "input_schema": tool["input_schema"]}
        for tool in tools
    ]
    choice_type = tool_choice["type"]
    parts = [
        "In this environment you have access to these tools, in JSON Schema format:",
        json.dumps(definitions, indent=2),
    ]
    if choice_type != "none":
        parts.append(CALL_FORMAT)
    parts.append(CHOICE_RULES[choice_type].format(name=tool_choice.get("name")))
    if tool_choice.get("disable_parallel_tool_use"):
        parts.append("Call at most one tool.")
    prompt = "\n\n".join(parts)
    return f"{prompt}\n\n{system}" if system else prompt


def tool_reply_schema(tools: list, tool_choice: dict) -> dict:
    """The --json-schema that forces a reply of {"text": ..., "tool_calls": [...]}."""
    if tool_choice["type"] == "tool":
        names = [tool_choice["name"]]
    else:
        names = [tool["name"] for tool in tools]
    calls = {
        "type": "array",
        "items": {
            "type": "object",
            "properties": {"name": {"type": "string", "enum": names}, "input_json": {"type": "string"}},
            "required": ["name", "input_json"],
            "additionalProperties": False,
        },
    }
    if tool_choice["type"] in ("any", "tool"):
        calls["minItems"] = 1
    return {
        "type": "object",
        "properties": {"text": {"type": "string"}, "tool_calls": calls},
        "required": ["text", "tool_calls"],
        "additionalProperties": False,
    }


def attempted_calls_to_content(blocks: list[dict], tools: list, tool_choice: dict) -> list[dict]:
    """Claude tried to call the client's tools itself instead of using "tool_calls": use those calls."""
    allowed = [tool_choice["name"]] if tool_choice["type"] == "tool" else [tool["name"] for tool in tools]
    content = [{"type": "text", "text": b["text"]} for b in blocks if b.get("type") == "text" and b["text"].strip()]
    calls = [b for b in blocks if b.get("type") == "tool_use" and b.get("name") in allowed]
    if not calls:
        raise LocalAPIError(500, "api_error", "The model tried to call a tool the client did not offer")
    if tool_choice.get("disable_parallel_tool_use"):
        calls = calls[:1]
    for call in calls:
        tool_input = call.get("input") if isinstance(call.get("input"), dict) else {}
        content.append({"type": "tool_use", "id": "toolu_local_" + uuid.uuid4().hex, "name": call["name"], "input": tool_input})
    return content


def tool_reply_to_content(reply: dict, tool_choice: dict) -> list[dict]:
    """Turn the model's {"text", "tool_calls"} reply into API content blocks."""
    content = []
    if reply.get("text", "").strip():
        content.append({"type": "text", "text": reply["text"]})
    calls = reply.get("tool_calls") or []
    if tool_choice.get("disable_parallel_tool_use"):
        calls = calls[:1]
    for call in calls:
        try:
            tool_input = json.loads(call["input_json"])
        except (KeyError, json.JSONDecodeError):
            raise LocalAPIError(500, "api_error", f"The model returned invalid JSON input for tool {call.get('name')}")
        if not isinstance(tool_input, dict):
            raise LocalAPIError(500, "api_error", f"The model returned a non-object input for tool {call.get('name')}")
        content.append({"type": "tool_use", "id": "toolu_local_" + uuid.uuid4().hex, "name": call["name"], "input": tool_input})
    if not content:
        content.append({"type": "text", "text": ""})
    return content
