# claude-local

A small local server that looks like the Claude API (`POST /v1/messages`) but answers by
running Claude Code headless (`claude -p`) on your Claude subscription. Point the official
`anthropic` SDK at it with one environment variable, and unset it to go back to the real API.

Local-only learning project. It listens on `127.0.0.1:8787` and is not meant for production.

## Setup

Needs Python 3.12, [uv](https://docs.astral.sh/uv/) and Claude Code (`claude`) installed and logged in.

1. Create a long-lived token: `claude setup-token`
2. Copy `.env.example` to `.env` and fill in:
   - `CLAUDE_CODE_OAUTH_TOKEN`: the token from step 1
   - `CLAUDE_CONFIG_DIR`: an empty folder just for this server (e.g. `~/.claude-local-config`),
     so your own CLAUDE.md, settings, plugins and hooks are not loaded
3. Start the server:

   ```bash
   uv run --env-file .env claude-local
   ```

## Use it from another project

```bash
export ANTHROPIC_BASE_URL=http://127.0.0.1:8787
export ANTHROPIC_API_KEY=dummy   # the SDK wants one; the server ignores it
```

```python
import anthropic

client = anthropic.Anthropic()
msg = client.messages.create(
    model="claude-sonnet-5-5",
    max_tokens=1024,
    messages=[{"role": "user", "content": "Hello!"}],
)
print(msg.content[0].text)
```

Or with curl:

```bash
curl http://127.0.0.1:8787/v1/messages -H "content-type: application/json" \
  -d '{"model": "claude-sonnet-5-5", "max_tokens": 1024, "messages": [{"role": "user", "content": "Hello!"}]}'
```

Tip: use `anthropic.Anthropic(max_retries=0)` while debugging, since the SDK retries 429/5xx.

## How it works

Each request runs `claude -p` in a fresh temp folder, with an environment built from scratch
and no built-in tools, MCP servers, slash commands or session history, so it behaves like a
bare API call. The prompt goes in on stdin, and the CLI's JSON output is turned back into an
API `Message`.

## Supported

- `model`, `system` (string or text blocks), `messages`
- Multi-turn conversations (flattened into one transcript prompt; consecutive same-role turns are combined)
- Structured output via `output_config.format` (`{"type": "json_schema", "schema": {...}}`)
- Tool use (custom tools), emulated: `tools`, `tool_choice`, `tool_use` / `tool_result` blocks, `stop_reason: "tool_use"`
- `usage` token counts (taken from the CLI)
- Errors in the Anthropic shape (`400`, `401`, `404`, `429`, `500`), so SDK exceptions like
  `anthropic.BadRequestError` work as usual

## Not supported

Rejected with `400 invalid_request_error`:
- `stream: true`
- Images and other content block types besides `text`, `tool_use`, `tool_result`
- Extended thinking (`thinking`)
- Assistant prefill (the last message must be `user`)
- `tools` together with `output_config.format`
- The old `output_format` parameter

Accepted but ignored:
- `max_tokens` (required, but not enforced), `temperature`, `top_p`, `top_k`, `stop_sequences`

Other gaps:
- `stop_reason` is only ever `end_turn` or `tool_use`
- At most one tool call per turn (the real API can do parallel calls); no server tools
- `tool_choice` `any`/`tool` are emulated even for models where the real API rejects them
- The CLI may think by default, so output tokens and latency are higher than with the API
- Slower than the API (each request starts a process); token counts include a little CLI overhead
- No concurrency limit: parallel requests all hit your subscription at once
