"""Scratch script: call create_message() with request bodies shaped like real API requests."""

import json

from claude_local.core import create_message
from claude_local.errors import LocalAPIError

REQUESTS = {
    "ok (system as blocks)": {
        "model": "claude-sonnet-5-5",
        "max_tokens": 1024,
        "system": [{"type": "text", "text": "Answer in exactly one sentence."}],
        "messages": [{"role": "user", "content": [{"type": "text", "text": "Why is the sky blue?"}]}],
    },
    "missing max_tokens": {
        "model": "claude-sonnet-5-5",
        "messages": [{"role": "user", "content": "Hi"}],
    },
    "assistant prefill": {
        "model": "claude-sonnet-5-5",
        "max_tokens": 1024,
        "messages": [{"role": "assistant", "content": "Sure,"}],
    },
    "image block": {
        "model": "claude-sonnet-5-5",
        "max_tokens": 1024,
        "messages": [{"role": "user", "content": [{"type": "image", "source": {}}]}],
    },
    "unknown model": {
        "model": "claude-nonexistent-9",
        "max_tokens": 1024,
        "messages": [{"role": "user", "content": "Hi"}],
    },
}

for name, body in REQUESTS.items():
    print(f"--- {name}")
    try:
        print(json.dumps(create_message(body), indent=2))
    except LocalAPIError as err:
        print(f"LocalAPIError {err.status} {err.type}: {err.message}")
