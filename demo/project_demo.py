r"""Show future scope and grounded project suggestions through MCP.

Usage:
    .\.venv\Scripts\python.exe demo\project_demo.py

The script starts the real MCP server over stdio, extracts future scope from
the three demo papers, analyses ``demo/sample_project`` with an explicit file
allowlist, and asks for improvement suggestions.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp_demo import configure_console, print_envelope, subprocess_env, truncate

ROOT = Path(__file__).resolve().parents[1]
DEMO_ARXIV_IDS = ("1706.03762", "1810.04805", "2005.11401")
PROJECT_FILES = [
    "demo/sample_project/README.md",
    "demo/sample_project/requirements.txt",
    "demo/sample_project/config.json",
    "demo/sample_project/src/data.py",
    "demo/sample_project/src/model.py",
    "demo/sample_project/src/train.py",
    "demo/sample_project/src/evaluate.py",
]
PROJECT_SUMMARY = (
    "A small PyTorch satellite image classification project. It fine-tunes a "
    "ResNet-18 on 64x64 land-use patches and reports validation accuracy. The "
    "README lists missing augmentation, a missing held-out test split and a "
    "missing inference export."
)


def print_future_scope(envelope: dict[str, Any]) -> None:
    items = (envelope.get("data") or {}).get("items") or []
    if not items:
        print("  no verified future-scope items")
        return
    for index, item in enumerate(items, start=1):
        print(
            f"  {index}. [{item.get('type')}, {item.get('confidence')}, "
            f"{item.get('provenance')}] {truncate(item.get('text'), 260)}"
        )
        for evidence in (item.get("evidence") or [])[:1]:
            page = evidence.get("page")
            page_text = f"p.{page}" if page is not None else "no page"
            print(
                f"     evidence: {evidence.get('section')} {page_text} "
                f"chunk={str(evidence.get('chunk_id'))[:8]}…"
            )
            print(f"       “{truncate(evidence.get('excerpt'), 220)}”")


def print_analysis(envelope: dict[str, Any]) -> dict[str, Any]:
    data = envelope.get("data") or {}
    print(f"  status={envelope.get('status')}")
    print(f"  task_type: {data.get('task_type')}")
    print(f"  stack: {', '.join(data.get('stack') or []) or 'none'}")
    print(f"  existing methods: {', '.join(data.get('existing_methods') or []) or 'none'}")
    print("  apparent gaps:")
    for gap in data.get("apparent_gaps") or []:
        print(f"    - {truncate(gap, 220)}")
    print("  files read:")
    for item in data.get("files_read") or []:
        print(f"    - {item.get('path')} ({item.get('bytes')} bytes)")
    skipped = data.get("files_skipped") or []
    if skipped:
        print("  files skipped:")
        for item in skipped:
            print(f"    - {item.get('path')}: {item.get('reason')}")
    for warning in envelope.get("warnings") or []:
        print(f"  warning [{warning.get('code')}] {truncate(warning.get('message'))}")
    return data


def print_suggestions(envelope: dict[str, Any]) -> None:
    suggestions = (envelope.get("data") or {}).get("suggestions") or []
    if not suggestions:
        print("  no linked suggestions")
        return
    for index, item in enumerate(suggestions, start=1):
        papers = ", ".join(
            truncate(paper.get("title"), 60) for paper in item.get("related_papers") or []
        )
        print(f"  {index}. suggestion ({item.get('effort')}, {item.get('provenance')})")
        print(f"     authors' statement: {truncate(item.get('authors_statement'), 240)}")
        print(f"     our suggestion:     {truncate(item.get('suggestion'), 240)}")
        print(f"     project fact:       {truncate(item.get('project_fact'), 200)}")
        print(f"     benefit:            {truncate(item.get('benefit'), 200)}")
        print(f"     related papers:     {papers or 'none'}")
        evidence = (item.get("future_scope") or {}).get("evidence") or []
        if evidence:
            first = evidence[0]
            print(
                f"     evidence:           {first.get('section')} p.{first.get('page')} "
                f"“{truncate(first.get('excerpt'), 180)}”"
            )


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

        paper_ids: list[str] = []
        for arxiv_id in DEMO_ARXIV_IDS:
            result = await client.call_tool("get_paper", {"paper_id": arxiv_id})
            envelope = result.structured_content or {}
            print_envelope(f"get_paper({arxiv_id})", envelope)
            data = envelope.get("data") or {}
            if envelope.get("status") == "error" or not data:
                print("  demo papers are not indexed; run demo/ingest_demo.py first")
                return 1
            paper_ids.append(data["id"])
            print(f"  {data['id']} | {truncate(data['title'], 90)}")

        print("\n=== Future scope by paper ===")
        for paper_id in paper_ids:
            result = await client.call_tool(
                "extract_future_scope",
                {"paper_id": paper_id, "include_limitations": True},
            )
            envelope = result.structured_content or {}
            print_envelope(f"extract_future_scope({paper_id})", envelope)
            print_future_scope(envelope)

        print("\n=== Project analysis (explicit allowlist) ===")
        result = await client.call_tool(
            "analyse_project",
            {"summary": PROJECT_SUMMARY, "files": PROJECT_FILES},
        )
        analysis_envelope = result.structured_content or {}
        print_envelope("analyse_project(demo/sample_project)", analysis_envelope)
        project_context = print_analysis(analysis_envelope)

        print("\n=== Grounded suggestions ===")
        result = await client.call_tool(
            "suggest_improvements",
            {
                "project_context": project_context,
                "paper_ids": paper_ids,
                "max_items": 5,
            },
        )
        suggestion_envelope = result.structured_content or {}
        print_envelope("suggest_improvements(3 papers + sample project)", suggestion_envelope)
        print_suggestions(suggestion_envelope)
        return 0


if __name__ == "__main__":
    configure_console()
    try:
        raise SystemExit(asyncio.run(run_demo()))
    except KeyboardInterrupt:
        raise SystemExit(130) from None
