"""create_message(): the POST /v1/messages API flow"""

import json

from claude_local.convert import cli_to_message, messages_to_prompt, structured_output, system_to_text, validate_messages
from claude_local.errors import bad_request
from claude_local.runner import run_claude
from claude_local.tools import (
    attempted_calls_to_content,
    tool_reply_schema,
    tool_reply_to_content,
    tools_system_prompt,
    validate_tools,
)


def validate_body(body: dict) -> None:
    """Check the fields and raise a 400 for anything wrong"""
    if not isinstance(body.get("model"), str) or not body["model"]:
        raise bad_request("model: field required")
    if not isinstance(body.get("max_tokens"), int) or body["max_tokens"] < 1:
        raise bad_request("max_tokens: field required (a positive integer)")
    if body.get("stream"):
        raise bad_request("stream: true is not supported yet")
    if (body.get("thinking") or {}).get("type", "disabled") != "disabled":
        raise bad_request("thinking is not supported yet")
    if "output_format" in body:
        raise bad_request("output_format is deprecated: use output_config.format")


def output_schema(body: dict) -> dict | None:
    """The JSON schema from output_config.format, or None if no structured output was asked for."""
    output_format = (body.get("output_config") or {}).get("format")
    if output_format is None:
        return None
    if (
        not isinstance(output_format, dict)
        or output_format.get("type") != "json_schema"
        or not isinstance(output_format.get("schema"), dict)
    ):
        raise bad_request('output_config.format: expected {"type": "json_schema", "schema": {...}}')
    return output_format["schema"]


def create_message(body: dict) -> dict:
    """Handle one Messages API request body and return an API Message dict."""
    validate_body(body)
    messages = body.get("messages")
    validate_messages(messages)
    message_prompt = messages_to_prompt(messages)
    system_prompt = system_to_text(body.get("system"))
    model = body["model"]
    schema = output_schema(body)

    tools = body.get("tools")
    if tools:
        if schema is not None:
            raise bad_request("tools together with output_config.format is not supported")
        return create_tool_message(body, tools, message_prompt, system_prompt)

    cli_json_response = run_claude(message_prompt, model, system_prompt, schema)
    if schema is None:
        return cli_to_message(cli_json_response, model)
    answer = json.dumps(structured_output(cli_json_response))
    return cli_to_message(cli_json_response, model, [{"type": "text", "text": answer}])


def create_tool_message(body: dict, tools: list, message_prompt: str, system_prompt: str | None) -> dict:
    """The tools path: tools go into the system prompt, tool calls come back through --json-schema."""
    model = body["model"]
    tool_choice = body.get("tool_choice") or {"type": "auto"}
    validate_tools(tools, tool_choice)
    system_prompt = tools_system_prompt(tools, tool_choice, system_prompt)
    if tool_choice["type"] == "none":
        return cli_to_message(run_claude(message_prompt, model, system_prompt), model)
    schema = tool_reply_schema(tools, tool_choice)
    cli_json_response = run_claude(message_prompt, model, system_prompt, schema, allow_tool_attempts=True)
    reply = cli_json_response.get("structured_output")
    if reply is not None:
        content = tool_reply_to_content(reply, tool_choice)
    else:
        content = attempted_calls_to_content(cli_json_response["assistant_blocks"], tools, tool_choice)
    return cli_to_message(cli_json_response, model, content)
