# Claude Code MCP setup

This page configures the ResearchBridge MCP server for Claude Code on Windows.
It was verified with Claude Code 2.1.175 and Python 3.13 in this checkout.
For OpenCode and Google Antigravity, including the per-tool compatibility
matrix, see [`clients.md`](clients.md).

## Before you start

- The virtual environment exists at `.venv\Scripts\python.exe`.
- `.env` exists and contains `RESEARCHBRIDGE_API_TOKEN`, `DATABASE_URL`, and the
  LLM settings. The server reads `.env` from the repository root; do not put the
  token in Claude Code's configuration.
- PostgreSQL is running:

  ```powershell
  docker compose up -d db
  ```

- Migrations and the demo user exist. From the repository root:

  ```powershell
  cd backend
  ..\.venv\Scripts\alembic upgrade head
  ..\.venv\Scripts\python -m app.scripts.seed_demo
  cd ..
  ```

## Add the server

The repository includes `scripts/run_mcp_server.cmd`. It resolves the repository
root, sets `PYTHONPATH`, and runs `python -m mcp_server.server`.

Use the launcher instead of passing `-m` directly. In PowerShell, Claude Code's
CLI can parse `-m` as its own option, and `claude mcp add-json` is sensitive to
PowerShell quote handling.

From the repository root, run:

```powershell
claude mcp add researchbridge "C:\Users\ASUS\OneDrive\Desktop\ResearchBridge\scripts\run_mcp_server.cmd"
```

Replace the path with your checkout. The default scope is `local`, which means
the server is available only in this project. To make it available in every
Claude Code project, use user scope:

```powershell
claude mcp add -s user researchbridge "C:\path\to\ResearchBridge\scripts\run_mcp_server.cmd"
```

## Verify

```powershell
claude mcp list
claude mcp get researchbridge
```

Expected output:

```text
researchbridge: C:\Users\ASUS\OneDrive\Desktop\ResearchBridge\scripts\run_mcp_server.cmd  - ✔ Connected
```

```text
researchbridge:
  Scope: Local config (private to you in this project)
  Status: ✔ Connected
  Type: stdio
  Command: C:\Users\ASUS\OneDrive\Desktop\ResearchBridge\scripts\run_mcp_server.cmd
  Args:
  Environment:
```

If `claude mcp list` shows `✘ Failed to connect`, run the launcher directly to
see its error output:

```powershell
.\scripts\run_mcp_server.cmd
```

The process waits for MCP messages on standard input. Press `Ctrl+C` after
checking the output. A missing token or database error is printed to stderr.

## Use it in Claude Code

Start Claude Code in the repository:

```powershell
claude
```

Run `/mcp` to confirm that `researchbridge` is connected and lists the fifteen
tools: `search_papers`, `get_paper`, `read_paper`, `summarize_paper`,
`extract_methodology`, `extract_results`, `extract_future_scope`,
`analyse_project`, `suggest_improvements`, `find_citations`,
`find_implementation`, `explain_equation`, `find_research_gaps`, `ask_paper`
and `compare_papers`.

Example prompt:

```text
Use ResearchBridge to summarize arXiv 1706.03762 and compare it with
1810.04805 and 2005.11401. Cite the evidence for every field.
```

Project intelligence example:

```text
Extract future scope from arXiv 1706.03762, 1810.04805 and 2005.11401.
Then analyse demo/sample_project using only README.md, requirements.txt,
config.json and the files in src/, and suggest improvements linked to the
papers and to project facts.
```

The server resolves and indexes papers lazily. The first call for a paper can
take up to 60 seconds while ingestion runs.

## Remove the server

```powershell
claude mcp remove researchbridge -s local
```

Use `-s user` if you added the server at user scope.

## Verified transcript

These commands were run in this checkout on 2 December 2026:

```text
> claude mcp add researchbridge "C:\Users\ASUS\OneDrive\Desktop\ResearchBridge\scripts\run_mcp_server.cmd"
Added stdio MCP server researchbridge with command: C:\Users\ASUS\OneDrive\Desktop\ResearchBridge\scripts\run_mcp_server.cmd  to local config
File modified: C:\Users\ASUS\.claude.json [project: C:\Users\ASUS\OneDrive\Desktop\ResearchBridge]

> claude mcp list
Checking MCP server health…

researchbridge: C:\Users\ASUS\OneDrive\Desktop\ResearchBridge\scripts\run_mcp_server.cmd  - ✔ Connected

> claude mcp get researchbridge
researchbridge:
  Scope: Local config (private to you in this project)
  Status: ✔ Connected
  Type: stdio
  Command: C:\Users\ASUS\OneDrive\Desktop\ResearchBridge\scripts\run_mcp_server.cmd
  Args:
  Environment:
```

## Troubleshooting

- **`error: unknown option '-m'`**: use `scripts/run_mcp_server.cmd` instead of
  passing `python -m mcp_server.server` after `--`.
- **`Invalid configuration: : Invalid input` from `claude mcp add-json`**: this
  is PowerShell quote mangling. Use the launcher command above.
- **`✘ Failed to connect`**: run `.\scripts\run_mcp_server.cmd` manually. Check
  that `.env` has `RESEARCHBRIDGE_API_TOKEN`, that Docker is running, and that
  migrations have been applied.
- **`RESEARCHBRIDGE_API_TOKEN is not set`**: add it to `.env`, or export it in
  the shell before starting the server.
- **`ModuleNotFoundError: mcp_server`**: the launcher sets `PYTHONPATH`. Do not
  run `python mcp_server/server.py` from an unrelated working directory.
- **Moved the checkout**: re-add the server with the new launcher path.

The server is stdio-only. Do not open it in a browser. Never commit `.env` or
paste the API token into `.mcp.json` or `.claude.json`.
