# MCP client integrations

This page records how ResearchBridge was configured and exercised in three MCP
clients. It distinguishes what was actually run from what was not, so the
support matrix does not overstate coverage.

Verified on 4 December 2026 on Windows with:

| Component | Version |
| --- | --- |
| Python | 3.13.13 |
| MCP Python SDK | 2.3.0 |
| FastAPI | 0.165.0 |
| OpenCode | 2.3.0 |
| Google Antigravity CLI (`agy`) | 1.5.24 |
| Claude Code | 2.1.175 (connection check on 2 December 2026) |

The server supports **stdio** (local) and **Streamable HTTP** (`--transport http --host 127.0.0.1 --port 8001 --path /mcp`) with the same hashed bearer-token lookup. Local clients below launch `scripts/run_mcp_server.cmd` (Windows) or `scripts/run_mcp_server.sh` (macOS/Linux), which set `PYTHONPATH` and run `python -m mcp_server.server`. The server reads `.env` from the repository root by absolute path, so the API token does not need to be copied into a client configuration file.

## Test fixture

The client runs used an offline backend so the full tool contract could be
exercised without Docker:

- SQLite database and local storage instead of PostgreSQL.
- `EMBEDDING_PROVIDER=hash` instead of sentence-transformers.
- `LLM_PROVIDER=extractive` instead of a hosted model.

This changes extraction quality, not the MCP schema. The same services, bearer
token lookup, envelope, evidence objects, `not_reported` fields and provenance
tags are used as in production. A production setup should follow
[`mcp-setup.md`](mcp-setup.md) and use PostgreSQL plus a configured LLM.

The fixture used arXiv `1706.03762` (Attention Is All You Need) and
`1810.04805` (BERT). Paper IDs in the transcripts below are local to that
fixture; use `search_papers` or `get_paper` to obtain IDs in another database.

## Per-tool results

`Pass` means the client discovered the tool, called it, and received the common
envelope. The observed result is from the fixture described above. Warnings are
reported separately because several are expected offline and are not client
failures.

| Tool | OpenCode 2.3.0 | Antigravity CLI 1.5.24 | Claude Code 2.1.175 | Observed result |
| --- | --- | --- | --- | --- |
| `search_papers` | Pass | Pass | Not run this session | 3 results; `SOURCE_UNAVAILABLE` for one upstream source |
| `get_paper` | Pass | Pass | Not run this session | Metadata for the resolved paper |
| `read_paper` | Pass | Pass | Not run this session | 6 sections (`abstract`, 5 `method`) |
| `summarize_paper` | Pass | Pass | Not run this session | 6 fields, all `found` |
| `extract_methodology` | Pass | Pass | Not run this session | 4 fields, all `found` |
| `extract_results` | Pass | Pass | Not run this session | 4 fields, all `not_reported` with the extractive provider |
| `extract_future_scope` | Pass | Pass | Not run this session | 1 item |
| `analyse_project` | Pass | Pass | Not run this session | 3 allowlisted files read |
| `suggest_improvements` | Pass | Pass | Not run this session | 1 suggestion linked to a paper and project facts |
| `find_citations` | Pass | Pass | Not run this session | 5 references and 5 citing papers |
| `find_implementation` | Pass | Pass | Not run this session | 0 repositories; `SOURCE_UNAVAILABLE`, `NO_IMPLEMENTATION` |
| `explain_equation` | Pass | Pass | Not run this session | 0 symbols; `NO_SYMBOLS` |
| `find_research_gaps` | Pass | Pass | Not run this session | 1 gap |
| `ask_paper` | Pass | Pass | Not run this session | Answer status `found`, 1 evidence item |
| `compare_papers` | Pass | Pass | Not run this session | 2 papers, 4 aspect cells |

Claude Code per-tool calls were intentionally not run in this session. Its
stdio registration, connection health and tool listing were verified separately
on 2 December 2026; see [`mcp-setup.md`](mcp-setup.md). Do not read the
`Not run this session` cells as failures.

Resources and prompts were verified through the Python MCP stdio harness:
`library://papers`, `paper://{paper_id}` and the three server prompts are
registered. The OpenCode and Antigravity runs above exercised tools only.

## Configuration differences

| Item | Claude Code | OpenCode | Antigravity |
| --- | --- | --- | --- |
| Registration | `claude mcp add` | `opencode mcp add` or `opencode.json` | `agy mcp add` or `mcp_config.json` |
| Project config | `.mcp.json` (shared) or local scope in `~/.claude.json` | `opencode.json` in the project root | `.agents/mcp_config.json` (documented; see limitation below) |
| User/global config | `-s user` scope | `--global` flag | `~/.gemini/config/mcp_config.json` |
| Root key | `mcpServers` | `mcp.servers` | `mcpServers` |
| Command shape | One executable string plus args | Array of command and args | `command` plus `args` array |
| Environment | Inherited shell environment; `.env` read by the server | `environment` map | `env` map |
| Health check | `claude mcp list` probes the server | `opencode mcp list` shows connected | `agy mcp list` shows enabled, not live health |
| Timeout | Client default | Client default | Optional `timeoutSeconds` |

### Claude Code

Use the launcher, not `python -m ...`; PowerShell can parse `-m` as a Claude
Code option.

```powershell
claude mcp add researchbridge "C:\path\to\ResearchBridge\scripts\run_mcp_server.cmd"
claude mcp list
```

Add `-s user` to make it available in every project. The full walkthrough and
the 2 December 2026 transcript are in [`mcp-setup.md`](mcp-setup.md).

### OpenCode

OpenCode 2.3.0 stores local servers under `mcp.servers`. The CLI writes the
correct shape for the installed version:

```powershell
opencode mcp add researchbridge -- "C:\path\to\ResearchBridge\scripts\run_mcp_server.cmd"
opencode mcp list
```

The resulting `opencode.json` is:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "researchbridge": {
        "type": "local",
        "command": [
          "C:\\path\\to\\ResearchBridge\\scripts\\run_mcp_server.cmd"
        ]
      }
    }
  }
}
```

Add `--env KEY=value` before `--` if the server must use a non-default
database or provider. Keep real tokens in `.env`, not in a committed
`opencode.json`.

### Google Antigravity

The official configuration is an `mcpServers` map in
`~/.gemini/config/mcp_config.json` (global) or `.agents/mcp_config.json`
(workspace). The CLI also supports registration:

```powershell
agy mcp add researchbridge "C:\path\to\ResearchBridge\scripts\run_mcp_server.cmd"
agy mcp list
```

Equivalent JSON:

```json
{
  "mcpServers": {
    "researchbridge": {
      "command": "C:\\path\\to\\ResearchBridge\\scripts\\run_mcp_server.cmd",
      "args": [],
      "env": {},
      "timeoutSeconds": 600
    }
  }
}
```

`timeoutSeconds` is optional. It is useful because the first call for a paper
can wait up to 60 seconds for lazy ingestion, and client defaults may be
shorter. In this environment, `agy mcp list` did not pick up the workspace
`.agents/mcp_config.json`; adding the server to the global config worked. This
was tested with the CLI, not the Antigravity IDE or app.

`agy mcp list` reports configuration state (`enabled`), not a live connection.
Verify with a prompt that calls a tool, for example:

```powershell
agy -p "Use the researchbridge MCP server tool search_papers to search for 'attention is all you need' with limit 3. Report the number of results."
```

## Transcripts

### OpenCode

```text
> opencode mcp list
✓ researchbridge  connected
```

Live calls through the OpenCode client returned:

```json
{"search":{"status":"ok","results":2,"warnings":["SOURCE_UNAVAILABLE"]},
 "summary":{"status":"ok","fields":6,"found":6},
 "scope":{"status":"ok","items":1},
 "gaps":{"status":"ok","gaps":1},
 "analysis":{"status":"ok","task_type":"unknown","files_read":2},
 "suggestions":{"status":"ok","count":1},
 "compare":{"status":"ok","papers":2,"cells":4}}
```

```json
{"read":{"status":"ok","sections":6},
 "methodology":{"status":"ok","fields":4},
 "results":{"status":"ok","fields":4},
 "citations":{"status":"ok","references":5,"citing":5},
 "implementation":{"status":"ok","repositories":0,
                   "warnings":["SOURCE_UNAVAILABLE","NO_IMPLEMENTATION"]},
 "equation":{"status":"ok","symbols":0,"warnings":["NO_SYMBOLS"]},
 "ask":{"status":"ok","answer_status":"found","evidence":1}}
```

### Antigravity CLI

```text
> agy mcp add ... researchbridge "C:\...\scripts\run_mcp_server.cmd"
Added MCP server "researchbridge" (stdio)

> agy mcp list
NAME                 TYPE   STATUS   COMMAND/URL
researchbridge       stdio  enabled  C:\...\scripts\run_mcp_server.cmd
```

```text
> agy -p "Use the researchbridge MCP server tool search_papers to search for
  'attention is all you need' with limit 3. Then report only the title of the
  first result and the number of results."
- Title of the first result: Do You Even Need Attention? A Stack of Feed-Forward
  Layers Does Surprisingly Well on ImageNet
- Number of results: 3
```

```text
> agy -p "... call summarize_paper ... then ask_paper ..."
- Number of summary fields: 6
- Summary fields with status found: 6
- ask_paper data status: found
```

The grouped runs also returned:

```text
find_citations        ok   5 references, 5 citing
find_implementation   ok   0 repositories   SOURCE_UNAVAILABLE, NO_IMPLEMENTATION
explain_equation      ok   0 symbols        NO_SYMBOLS
find_research_gaps    ok   1 gap
analyse_project       ok   3 files read
suggest_improvements  ok   1 suggestion
compare_papers        ok   2 papers, 4 cells
```

### Claude Code

The 2 December 2026 connection transcript is in
[`mcp-setup.md`](mcp-setup.md):

```text
> claude mcp list
researchbridge: C:\...\scripts\run_mcp_server.cmd  - Connected
```

No per-tool Claude Code calls were made in the 4 December session.

## Warnings seen during verification

These are service-level warnings, not client failures:

- `SOURCE_UNAVAILABLE`: one academic source was unreachable or rate-limited.
  Other sources still returned results; the envelope remains `ok`.
- `PAPER_UNAVAILABLE`: a search result's DOI or arXiv id is already held by a
  private upload the caller cannot access. The result is skipped rather than
  exposing another user's paper.
- `NO_IMPLEMENTATION`: the paper has no repository link in the sources checked.
  ResearchBridge does not guess repositories.
- `NO_SYMBOLS`: the requested equation was not found in the indexed text, or the
  extractive provider could not map its symbols. Undefined symbols are reported
  with `defined_in_paper=false`.
- `extract_results` fields marked `not_reported`: the extractive provider found
  no supporting sentence in the indexed sections. A configured LLM may return
  different results.
- `compare_papers` requires 2 to 6 paper IDs. A one-paper request is a contract
  validation error, not a server crash.

## 9 December 2026 verification update

- **Python MCP stdio client (`mcp 2.3.0`)** against `scripts/run_mcp_server.cmd` (SQLite + `EMBEDDING_PROVIDER=hash` + `LLM_PROVIDER=extractive`, 3 ingested demo papers): **all 15 tools** returned `status=ok`, both resources (`library://papers`, `paper://{paper_id}`) returned `ok`, and all 3 prompts (`literature_review`, `implement_from_paper`, `improve_my_project`) returned `messages=1`.
- **Streamable HTTP transport (`mcp_server.server:build_http_app`)**: verified in `backend/tests/test_mcp.py::test_streamable_http_requires_valid_bearer_token` (401 `UNAUTHORIZED` on missing/invalid bearer token, 200 on valid `initialize`).
- **Antigravity IDE (`~/.gemini/config/mcp_config.json`)**: registered `researchbridge` pointing to `scripts/run_mcp_server.cmd`. A live IDE chat restart was not performed in this session to invoke tools from the IDE UI.
- **Claude Code (`2.1.220`)**: `claude mcp add` and `claude mcp list` verified `researchbridge - √ Connected`; `claude -p` returned `Not logged in · Please run /login`, so per-tool calls via Claude Code remain unrun on this host.

## Known limitations

- Streamable HTTP transport (`--transport http`) is verified by automated ASGI tests; it has not yet been tested against a remote hosted client over the network.
- Antigravity workspace configuration was not loaded by `agy mcp list` 1.5.24; use `~/.gemini/config/mcp_config.json`.
- Claude Code `2.1.220` connection is verified, but per-tool execution requires an authenticated Claude Code session (`/login`).
- Antigravity's CLI list command does not probe server health; a successful
  `enabled` row is not proof that the server starts.
- Claude Code was not exercised per tool in this session, by request. Only its
  connection and tool listing are verified.
- The fixture used hash embeddings and the extractive provider, so content
  quality is deliberately lower than a production run. It still exercises the
  full envelope, evidence, warning and provenance contract.
- First access to a paper can take up to 60 seconds while ingestion runs. Raise
  client timeouts if a tool call is cut off.
- The launcher is a Windows `.cmd` file. On macOS or Linux, run the virtual
  environment's Python with `PYTHONPATH` set to the repository root and
  `-m mcp_server.server`.
- Never commit a real token or a client config containing one. The fixture
  environment variables used during verification were temporary and removed.
