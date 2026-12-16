"""Scratch script for Lessons 7 and 7b: structured output and emulated tool use.

Run offline (no CLI calls):  uv run python playground/try_structured_and_tools.py --offline
Run everything:              uv run --env-file .env python playground/try_structured_and_tools.py
"""

import json
import sys

from claude_local.convert import messages_to_prompt
from claude_local.core import create_message
from claude_local.errors import LocalAPIError
from claude_local.tools import tool_reply_schema, tools_system_prompt

MODEL = "claude-sonnet-5-5"

WEATHER_TOOL = {
    "name": "get_weather",
    "description": "Get the current weather for a city. Returns the temperature in Celsius and a short description.",
    "input_schema": {
        "type": "object",
        "properties": {"city": {"type": "string", "description": "City name, e.g. Paris"}},
        "required": ["city"],
    },
}


def show(title: str, value: object) -> None:
    print(f"=== {title}")
    print(value if isinstance(value, str) else json.dumps(value, indent=2))
    print()


def try_request(title: str, body: dict) -> dict | None:
    try:
        response = create_message(body)
    except LocalAPIError as err:
        show(title, f"LocalAPIError {err.status} {err.type}: {err.message}")
        return None
    show(title, {"content": response["content"], "stop_reason": response["stop_reason"]})
    return response


# --- Offline: what the model will see -----------------------------------------------------------
show("tools system prompt (auto)", tools_system_prompt([WEATHER_TOOL], {"type": "auto"}, "Be brief."))
show("reply schema (auto)", tool_reply_schema([WEATHER_TOOL], {"type": "auto"}))
history = [
    {"role": "user", "content": "What's the weather in Paris?"},
    {"role": "assistant", "content": [
        {"type": "text", "text": "Let me check."},
        {"type": "tool_use", "id": "toolu_1", "name": "get_weather", "input": {"city": "Paris"}},
    ]},
    {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": "18°C, light rain"}]},
]
show("history with tool blocks, flattened", messages_to_prompt(history))

base = {"model": MODEL, "max_tokens": 1024, "messages": [{"role": "user", "content": "Hi"}]}
try_request("error: deprecated output_format", {**base, "output_format": {"type": "json_schema", "schema": {}}})
try_request("error: server tool", {**base, "tools": [{"type": "web_search_20250305", "name": "web_search"}]})
try_request("error: tools + output_config", {**base, "tools": [WEATHER_TOOL], "output_config": {"format": {"type": "json_schema", "schema": {"type": "object"}}}})

if "--offline" in sys.argv:
    sys.exit()

# --- Lesson 7: structured output ----------------------------------------------------------------
try_request("structured output", {
    "model": MODEL,
    "max_tokens": 1024,
    "messages": [{"role": "user", "content": "Extract: John Smith (john@example.com) wants the Enterprise plan."}],
    "output_config": {"format": {"type": "json_schema", "schema": {
        "type": "object",
        "properties": {"name": {"type": "string"}, "email": {"type": "string"}, "plan": {"type": "string"}},
        "required": ["name", "email", "plan"],
        "additionalProperties": False,
    }}},
})

# --- Lesson 7b: a full tool-use round trip, the way a client's agent loop does it ----------------
messages = [{"role": "user", "content": "What's the weather in Paris right now?"}]
first = try_request("tools, request 1 (expect tool_use)", {"model": MODEL, "max_tokens": 1024, "tools": [WEATHER_TOOL], "messages": messages})
if first and first["stop_reason"] == "tool_use":
    call = next(block for block in first["content"] if block["type"] == "tool_use")
    messages += [
        {"role": "assistant", "content": first["content"]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": call["id"], "content": "18°C, light rain"}]},
    ]
    try_request("tools, request 2 with the tool_result (expect end_turn)", {"model": MODEL, "max_tokens": 1024, "tools": [WEATHER_TOOL], "messages": messages})

try_request("tool_choice none (expect text only)", {
    "model": MODEL, "max_tokens": 1024, "tools": [WEATHER_TOOL], "tool_choice": {"type": "none"},
    "messages": [{"role": "user", "content": "What's the weather in Paris? Just say whether you could check."}],
})
