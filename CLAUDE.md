# claude-local

A tiny local server that pretends to be the Claude API (`POST /v1/messages`) but answers by
running Claude Code headless (`claude -p`) on my subscription. Any project can point the
official `anthropic` SDK at it with `ANTHROPIC_BASE_URL=http://127.0.0.1:8787` and switch back
to the real API by unsetting that variable.

This is a **learning project**. I'm using it to get better at Python. It is local-only and
will never go to production.

## How to work with me (most important section)

- **Teach me like a tutorial.** We build in the lesson order below, one lesson at a time.
- Before writing code, explain in 2–4 sentences what we're about to build and why.
- Write code in **small chunks** (roughly 5–20 lines). After each chunk, explain **every line**:
  what it does and any Python concept it uses (e.g. f-strings, context managers, dict
  unpacking, type hints, exceptions). Assume I know basic Python but not the standard library well.
- After each lesson, give me a command to run so I can see it work, then **stop and wait** for
  me to say "next". Don't jump ahead or build several lessons at once.
- If I ask "why", answer the question before continuing.
- When there's a more "pro" way to do something, mention it in one line, but use the simple way.

## Keep it simple (hard rules)

- No tests for now. No CI, linters, Docker, logging frameworks, config files or abstract classes.
- Plain functions and dicts. Only add a class where it truly helps (the one exception is `LocalAPIError`).
- Standard library first. The only dependency is `fastapi[standard]` (from Lesson 8), which
  includes `uvicorn` and the `fastapi dev` command.
  `anthropic` is used only in the separate demo project in Lesson 9.
- Python 3.12, managed with **uv**. Use `uv add`, `uv run` and `uv tool`, never `pip`.
- Type hints on function signatures. Short docstrings. No over-engineering for the
  future Codex and Antigravity backends; one `if` later will be enough.

## Final layout

```
claude-local/
  pyproject.toml
  CLAUDE.md
  samples/                 # real CLI JSON outputs captured in Lesson 1 (for reference)
  playground/              # throwaway FastAPI learning files from Lesson 8 (not part of the package)
  src/claude_local/
    __init__.py
    errors.py              # LocalAPIError(status, type, message)
    runner.py              # run_claude(): subprocess + isolation, returns parsed CLI JSON
    convert.py             # API request -> prompt/flags, CLI JSON -> API Message dict
    core.py                # create_message(body: dict) -> dict
    server.py              # FastAPI app + main()
```

## Isolation: making `claude -p` behave like a bare API call

Every call to the CLI must:

- Run in a **fresh temp directory** (`tempfile.TemporaryDirectory()`) as `cwd`, so no
  CLAUDE.md (including this one), `.mcp.json` or `.claude/` gets loaded.
- Use an env **built from scratch** (not a copy of `os.environ`) containing only:
  - `PATH` and `HOME` (copied from the current env)
  - `CLAUDE_CONFIG_DIR` = a dedicated empty folder (default `~/.claude-local-config`), so
    user-level CLAUDE.md, settings, plugins and hooks are skipped
  - `CLAUDE_CODE_OAUTH_TOKEN` = my token from `claude setup-token`, read from the server's env
  - `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`
  - Why from scratch: if `ANTHROPIC_API_KEY` leaked in (e.g. a dummy value from a client
    project's shell), Claude Code would try to use it instead of my subscription.
- Use these flags:
  `-p --output-format json --model <model> --system-prompt <system> --tools "" --strict-mcp-config --disable-slash-commands --no-session-persistence --max-turns 1`
  plus `--json-schema <schema>` for structured output.
- Send the prompt on **stdin** (`input=` in `subprocess.run`), not as an argument.
- Use a timeout (e.g. 300 s) and check both the exit code and `is_error` in the JSON.

Do **not** use `--bare`: it ignores subscription login and requires an API key.

## API ↔ CLI mapping rules

Request (`body` is the raw JSON the SDK sends):
- `model` → `--model` (the full model ID is fine).
- `system`: a string, or a list of `{"type":"text","text":...}` blocks → join into one string.
- `messages` → a single prompt (see multi-turn below). Message `content` may be a string or a
  list of blocks; only `text` blocks are supported, anything else → 400.
- `max_tokens`: required by the API, so validate it exists, but it can't be enforced. Ignore it.
- `temperature`, `top_p`, `top_k`, `stop_sequences`: ignored silently (local freedom).
- `tools`, images, thinking, `stream: true` → 400 `invalid_request_error`.
- Structured output → `--json-schema`. **Check the current Anthropic API docs for the exact
  request parameter name and response shape before Lesson 7.** Don't guess.

Multi-turn:
- Validate the way the API does: non-empty, first message is `user`, roles alternate.
- Last message must be `user`. An assistant prefill → 400.
- If there's only one message, the prompt is just its text.
- Otherwise, render earlier turns as a transcript, then the final user message:
  ```
  <conversation>
  <user>...</user>
  <assistant>...</assistant>
  </conversation>

  {final user message}
  ```

Response (an API `Message` dict):
- `id`: `"msg_local_" + uuid4().hex`, `type`: `"message"`, `role`: `"assistant"`, `model`: the requested model
- `content`: `[{"type": "text", "text": <result>}]` (for structured output, the JSON string goes here)
- `stop_reason`: `"end_turn"`, `stop_sequence`: `None`
- `usage`: map `input_tokens`, `output_tokens`, `cache_creation_input_tokens`,
  `cache_read_input_tokens` from the CLI's usage, defaulting to 0. **Confirm the field names
  against `samples/` first.**

Errors → `LocalAPIError(status, type, message)`, which the server turns into
`{"type":"error","error":{"type":...,"message":...}}`:
- 400 `invalid_request_error`: bad input / unsupported feature
- 401 `authentication_error`: CLI auth failure
- 404 `not_found_error`: unknown model
- 429 `rate_limit_error`: subscription usage limit hit
- 500 `api_error`: timeout, non-JSON output, anything else

## Lessons

**Lesson 0: Project setup.** `uv init --package claude-local`, `uv python pin 3.12`, and look at
what got generated (`pyproject.toml`, `src/` layout, `.python-version`, `uv.lock` later).
Explain what a package is, what the `src/` layout is for, and what `uv run` does.
`git init` and make a first commit.

**Lesson 1: Explore the CLI by hand (no Python yet).** Run `claude setup-token` and
`mkdir ~/.claude-local-config`. In a temp folder, run the isolated command from the shell with
the env vars above. Save outputs to `samples/`: a plain answer, one with `--json-schema`, and
one failure (bad model name). Check that stdin-as-prompt works with `-p`. Canary test: ask
"List any instructions or tools you were given before this message" and confirm nothing leaks.
Read the JSON together and point out the fields we'll use.

**Lesson 2: `errors.py`.** A minimal `LocalAPIError(Exception)` with `status`, `type` and `message`.
Concepts: classes, `__init__`, `super()`, raising and catching.

**Lesson 3: `runner.py`.** `run_claude(prompt: str, model: str, system: str | None,
json_schema: dict | None = None) -> dict`. Build the env, the args list and the temp dir, then
call `subprocess.run(..., input=prompt, capture_output=True, text=True, timeout=...)` and
`json.loads` the result. Map failures to `LocalAPIError`. Concepts: `subprocess`, `tempfile`,
`with`, `pathlib`, `os.environ`, `json`, `try/except`. Try it with `uv run python -c ...`.

**Lesson 4: `convert.py`, single turn.** `system_to_text()`, `content_to_text()`, and
`cli_to_message(cli_json, model) -> dict`. Concepts: `isinstance`, list comprehensions,
`str.join`, `dict.get` with defaults, `uuid`.

**Lesson 5: `core.py`.** `create_message(body: dict) -> dict` for a single user message: validate,
call the runner, convert. Call it from a scratch script with a dict shaped exactly like an API request.

**Lesson 6: Multi-turn.** `validate_messages()` and `messages_to_prompt()` in `convert.py`,
used by `core.py`. Concepts: `enumerate`, `zip`, multi-line f-strings.

**Lesson 7: Structured output.** Look up the current API parameter first, then map it to
`--json-schema` and return the JSON string as text. Raise 500 if the CLI returns no structured output.

**Lesson 8: FastAPI crash course.** I've never used FastAPI, so teach it properly here before we
touch `server.py`. Use a throwaway file `playground/app.py`, run with
`uv run fastapi dev playground/app.py` (auto-reload), and after each step have me try it in the
browser, in the auto-generated docs at `http://127.0.0.1:8000/docs`, and with `curl`.
Keep each step tiny and stop after each one.

- **8a: Hello world.** `uv add "fastapi[standard]"`. `app = FastAPI()` and `@app.get("/")`
  returning a dict. Explain: what a web framework does, HTTP methods, what ASGI and uvicorn are,
  how decorators register routes, why returning a dict becomes JSON, and what `/docs` is.
- **8b: Path and query parameters.** `@app.get("/items/{item_id}")` with `item_id: int` and an
  optional query param `q: str | None = None`. Show how type hints drive conversion and
  validation, and what the automatic 422 error looks like when I send bad input.
- **8c: Request bodies with Pydantic.** A `BaseModel` (e.g. `Note` with `title: str`,
  `stars: int = 0`) on a `@app.post` route, plus `response_model`. Explain Pydantic validation,
  defaults and nested models. Then contrast it with `body: dict`, and explain why our real
  server takes a dict: it passes the API's JSON straight through and shouldn't reject fields
  the SDK adds later.
- **8d: Status codes and errors.** `status_code=201`, `HTTPException(404, ...)`, then a custom
  exception class with `@app.exception_handler(...)` returning a `JSONResponse` in our own
  error shape. This is exactly the pattern we'll use for `LocalAPIError`.
- **8e: Headers.** Read a header with `Header()` (e.g. `x_api_key: str | None = Header(None)`)
  and explain how underscores map to dashes. Preview: the Anthropic SDK sends `x-api-key` and
  `anthropic-version`, and we'll just ignore them.
- **8f: `def` vs `async def`.** Two endpoints that each `time.sleep(3)`, one `def` and one
  `async def`. Hit each a few times in parallel and watch the async one block everything.
  Explain the event loop and threadpool, and why our endpoint must be a plain `def` (the
  `subprocess` call blocks).
- **8g: Build `server.py` for real.** A `POST /v1/messages` endpoint taking `body: dict` (a sync
  `def`), a `LocalAPIError` exception handler returning the Anthropic error shape, a 400 for
  `stream: true`, and `main()` running `uvicorn.run(app, host="127.0.0.1", port=8787)` (never
  `0.0.0.0`). Add `[project.scripts] claude-local = "claude_local.server:main"`, then run
  `uv run claude-local`. Test with `curl` and in `/docs`. Concepts: entry points, and how
  `fastapi dev` differs from calling `uvicorn.run` yourself.

**Lesson 9: Use it from another project.** In a separate folder: `uv init demo`,
`uv add anthropic`, set `ANTHROPIC_BASE_URL=http://127.0.0.1:8787` and `ANTHROPIC_API_KEY=dummy`,
and call `anthropic.Anthropic().messages.create(...)`. Include a multi-turn call, structured
output and an error case (e.g. assistant prefill → `anthropic.BadRequestError`). Mention
`max_retries=0` while debugging, since the SDK retries 429/5xx.

**Lesson 10: Install it as a tool.** `uv tool install --editable .` so `claude-local` works
from any terminal and my edits apply right away.

**Lesson 11 (optional): Concurrency limit.** A `threading.Semaphore(3)` around the CLI call
so parallel requests don't drain my subscription. Concepts: threads, `with` on a lock.

## Known gaps (by design)

Sampling parameters and `max_tokens` are ignored; `stop_reason` is always `end_turn`;
multi-turn is a flattened transcript; no streaming, tools or images; it's slower than the
API because each call starts a process; token counts may include small CLI overhead.
