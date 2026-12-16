"""Scratch script for Lesson 6: show the flattened prompts, then make one real multi-turn call."""

import json

from claude_local.convert import messages_to_prompt, validate_messages
from claude_local.core import create_message
from claude_local.errors import LocalAPIError

HISTORIES = {
    "single message": [
        {"role": "user", "content": "Hi"},
    ],
    "three turns": [
        {"role": "user", "content": "Hi, my name is Sam."},
        {"role": "assistant", "content": [{"type": "text", "text": "Hello Sam! How can I help?"}]},
        {"role": "user", "content": "What's my name?"},
    ],
    "two user turns in a row (combined)": [
        {"role": "user", "content": "My favourite colour is green."},
        {"role": "user", "content": "And my favourite number is 7."},
        {"role": "assistant", "content": "Noted!"},
        {"role": "user", "content": "What are my favourites?"},
    ],
    "assistant prefill": [
        {"role": "user", "content": "Write a haiku."},
        {"role": "assistant", "content": "Autumn"},
    ],
}

for name, messages in HISTORIES.items():
    print(f"=== {name}")
    try:
        validate_messages(messages)
        print(messages_to_prompt(messages))
    except LocalAPIError as err:
        print(f"LocalAPIError {err.status} {err.type}: {err.message}")
    print()

print("=== real call: three turns")
body = {"model": "claude-sonnet-5-5", "max_tokens": 1024, "messages": HISTORIES["three turns"]}
print(json.dumps(create_message(body)["content"], indent=2))
