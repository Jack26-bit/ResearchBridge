r"""Run a real MCP stdio session against the ResearchBridge server.

Usage:
    .\.venv\Scripts\python.exe demo\mcp_demo.py

The script starts ``python -m mcp_server.server``, calls search_papers,
summarize_paper and compare_papers, and prints the envelopes plus the
evidence attached to each claim.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from typing import Any

from mcp import Client
from mcp.client.stdio import StdioServerParameters

ROOT = Path(__file__).resolve().parents[1]
DEMO_ARXIV_IDS = ("1706.03762", "1810.04805", "2005.11401")


def configure_console() -> None:
    """Make paper text printable on a non-UTF-8 Windows console."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def load_dotenv(path: Path) -> dict[str, str]:
    """Small .env reader so the demo has no extra dependencies."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key.strip()] = value
    return values


def subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    env.update(load_dotenv(ROOT / ".env"))
    token = env.get("RESEARCHBRIDGE_API_TOKEN") or env.get("DEMO_API_TOKEN")
    if not token:
        raise SystemExit("RESEARCHBRIDGE_API_TOKEN is not set. Run the seed script first.")
    env["RESEARCHBRIDGE_API_TOKEN"] = token
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(ROOT)
    return env


def truncate(value: Any, limit: int = 180) -> str:
    text = str(value).replace("\n", " ").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def print_envelope(label: str, envelope: dict[str, Any]) -> None:
    warnings = envelope.get("warnings") or []
    sources = envelope.get("sources") or []
    print(f"\n{label}")
    print(
        f"  status={envelope.get('status')} "
        f"sources={len(sources)} warnings={len(warnings)} "
        f"error={envelope.get('error')}"
    )
    for warning in warnings:
        print(f"  warning [{warning['code']}] {truncate(warning['message'])}")


def print_evidence(evidence: list[dict[str, Any]], indent: str = "      ") -> None:
    for item in evidence[:1]:
        page = item.get("page")
        page_text = f"p.{page}" if page is not None else "no page"
        print(
            f"{indent}evidence: {item.get('section')} {page_text} "
            f"({item.get('provenance')}, {item.get('confidence')}) "
            f"chunk={str(item.get('chunk_id'))[:8]}…"
        )
        print(f"{indent}  “{truncate(item.get('excerpt'), 150)}”")


async def run_demo() -> int:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server.server"],
        env=subprocess_env(),
        cwd=str(ROOT),
    )
    async with Client(params) as client:
        tools = await client.list_tools()
        print(f"MCP tools: {', '.join(sorted(tool.name for tool in tools.tools))}")

        search = await client.call_tool(
            "search_papers",
            {"query": "retrieval augmented generation", "limit": 3},
        )
        search_envelope = search.structured_content or {}
        print_envelope("search_papers", search_envelope)
        for result in (search_envelope.get("data") or {}).get("results", [])[:3]:
            print(
                f"  - {result['paper_id']} | {truncate(result['title'], 90)} "
                f"({result.get('year')}, {result.get('source')})"
            )

        paper_ids: list[str] = []
        titles: dict[str, str] = {}
        for arxiv_id in DEMO_ARXIV_IDS:
            result = await client.call_tool("get_paper", {"paper_id": arxiv_id})
            envelope = result.structured_content or {}
            print_envelope(f"get_paper({arxiv_id})", envelope)
            data = envelope.get("data") or {}
            if envelope.get("status") == "error" or not data:
                print("  demo papers are not indexed; aborting")
                return 1
            paper_ids.append(data["id"])
            titles[data["id"]] = data["title"]
            print(
                f"  {data['id']} | {truncate(data['title'], 90)} "
                f"| access={data.get('access_status')}"
            )

        summary = await client.call_tool(
            "summarize_paper", {"paper_id": paper_ids[0], "mode": "understand"}
        )
        summary_envelope = summary.structured_content or {}
        print_envelope("summarize_paper(1706.03762, mode=understand)", summary_envelope)
        fields = (summary_envelope.get("data") or {}).get("fields", [])
        for field in fields:
            print(f"  [{field['status']}] {field.get('name')}: {truncate(field.get('value'))}")
            if field.get("evidence"):
                print_evidence(field["evidence"])

        comparison = await client.call_tool("compare_papers", {"paper_ids": paper_ids})
        compare_envelope = comparison.structured_content or {}
        print_envelope("compare_papers(3 demo papers)", compare_envelope)
        data = compare_envelope.get("data") or {}
        print(f"  aspects: {', '.join(data.get('aspects', []))}")
        for aspect in data.get("aspects", []):
            print(f"  {aspect}:")
            for paper_id in paper_ids:
                cell = (data.get("cells") or {}).get(paper_id, {}).get(aspect, {})
                value = cell.get("value")
                print(
                    f"    {truncate(titles.get(paper_id), 45)}: "
                    f"[{cell.get('status')}] {truncate(value, 110)}"
                )
                if cell.get("evidence"):
                    print_evidence(cell["evidence"], indent="      ")
        print(f"  summary: {truncate(data.get('summary'), 500)}")
        print_evidence(data.get("summary_evidence") or [], indent="    ")
        return 0


if __name__ == "__main__":
    configure_console()
    try:
        raise SystemExit(asyncio.run(run_demo()))
    except KeyboardInterrupt:
        raise SystemExit(130) from None
