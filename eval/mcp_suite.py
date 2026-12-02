"""Call every ResearchBridge MCP tool over a real stdio session and validate schemas."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mcp import Client
from mcp.client.stdio import StdioServerParameters

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_TOOLS = (
    "search_papers",
    "get_paper",
    "read_paper",
    "summarize_paper",
    "extract_methodology",
    "extract_results",
    "ask_paper",
    "compare_papers",
)
SUMMARY_FIELDS = {"problem", "method", "dataset", "metrics", "results", "limitations"}
METHODOLOGY_FIELDS = {"algorithm", "architecture", "hyperparameter", "training_setup"}
RESULTS_FIELDS = {"dataset", "metric", "result", "baseline"}


def _payload(result: Any) -> dict[str, Any] | None:
    structured = getattr(result, "structured_content", None)
    if isinstance(structured, dict):
        if "status" in structured:
            return structured
        nested = structured.get("result")
        if isinstance(nested, dict) and "status" in nested:
            return nested
    for item in getattr(result, "content", None) or []:
        text = getattr(item, "text", None)
        if not text:
            continue
        try:
            parsed = json.loads(text)
        except (TypeError, json.JSONDecodeError):
            continue
        if isinstance(parsed, dict) and "status" in parsed:
            return parsed
    return None


def _envelope_valid(payload: Any) -> tuple[bool, str]:
    if not isinstance(payload, dict):
        return False, "response is not a JSON object"
    if payload.get("status") not in {"ok", "partial", "error"}:
        return False, "status must be ok, partial or error"
    if "data" not in payload:
        return False, "missing data key"
    if not isinstance(payload.get("sources"), list):
        return False, "sources must be a list"
    if not isinstance(payload.get("warnings"), list):
        return False, "warnings must be a list"
    if payload["status"] == "error":
        error = payload.get("error")
        if not isinstance(error, dict) or not error.get("code") or not error.get("message"):
            return False, "error status requires an error code and message"
    elif payload.get("error") is not None:
        return False, "error must be null unless status is error"
    return True, ""


def _evidence_valid(evidence: Any) -> bool:
    if not isinstance(evidence, list):
        return False
    for item in evidence:
        if not isinstance(item, dict):
            return False
        for key in ("paper_id", "chunk_id", "section", "excerpt", "provenance", "confidence"):
            if item.get(key) in (None, ""):
                return False
        if item["provenance"] not in {"published", "ai_suggested"}:
            return False
        if item["confidence"] not in {"high", "medium", "low"}:
            return False
    return True


def _fields_valid(data: Any, allowed: set[str] | None = None) -> tuple[bool, str]:
    if not isinstance(data, dict):
        return False, "data is not an object"
    fields = data.get("fields")
    if not isinstance(fields, list) or not fields:
        return False, "fields must be a non-empty list"
    for field in fields:
        if not isinstance(field, dict):
            return False, "field is not an object"
        if field.get("status") not in {"found", "not_reported"}:
            return False, "field status is invalid"
        if allowed is not None and field.get("name") not in allowed:
            return False, f"unexpected field name {field.get('name')!r}"
        if field["status"] == "found":
            if field.get("value") in (None, ""):
                return False, "found field has no value"
            if not _evidence_valid(field.get("evidence")):
                return False, "found field has invalid evidence"
        else:
            if field.get("value") is not None or field.get("evidence"):
                return False, "not_reported field has a value or evidence"
    return True, ""


def _search_valid(data: Any) -> tuple[bool, str]:
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        return False, "search data must contain a results list"
    for result in data["results"]:
        if not isinstance(result, dict):
            return False, "search result is not an object"
        for key in ("paper_id", "title", "source"):
            if not result.get(key):
                return False, f"search result is missing {key}"
    return True, ""


def _paper_valid(data: Any) -> tuple[bool, str]:
    if not isinstance(data, dict):
        return False, "paper data is not an object"
    for key in ("id", "title", "access_status"):
        if not data.get(key):
            return False, f"paper is missing {key}"
    return True, ""


def _read_valid(data: Any) -> tuple[bool, str]:
    if not isinstance(data, dict) or not isinstance(data.get("sections"), list):
        return False, "read data must contain a sections list"
    for section in data["sections"]:
        if not isinstance(section, dict) or not section.get("name"):
            return False, "section is missing a name"
        if "text" not in section:
            return False, "section is missing text"
    return True, ""


def _summary_valid(data: Any) -> tuple[bool, str]:
    valid, message = _fields_valid(data, SUMMARY_FIELDS)
    if not valid:
        return valid, message
    if data.get("mode") not in {"skim", "understand", "reproduce"}:
        return False, "summary mode is invalid"
    return True, ""


def _methodology_valid(data: Any) -> tuple[bool, str]:
    return _fields_valid(data, METHODOLOGY_FIELDS)


def _results_valid(data: Any) -> tuple[bool, str]:
    return _fields_valid(data, RESULTS_FIELDS)


def _answer_valid(data: Any) -> tuple[bool, str]:
    if not isinstance(data, dict):
        return False, "answer data is not an object"
    if data.get("status") not in {"found", "not_reported"}:
        return False, "answer status is invalid"
    if data["status"] == "found":
        if data.get("value") in (None, ""):
            return False, "found answer has no value"
        if not _evidence_valid(data.get("evidence")):
            return False, "found answer has invalid evidence"
    elif data.get("value") is not None or data.get("evidence"):
        return False, "not_reported answer has a value or evidence"
    return True, ""


def _compare_valid(data: Any) -> tuple[bool, str]:
    if not isinstance(data, dict):
        return False, "compare data is not an object"
    papers = data.get("papers")
    aspects = data.get("aspects")
    cells = data.get("cells")
    if not isinstance(papers, list) or not isinstance(aspects, list) or not isinstance(cells, dict):
        return False, "compare data is missing papers, aspects or cells"
    for paper_id in papers:
        paper_cells = cells.get(paper_id)
        if not isinstance(paper_cells, dict):
            return False, f"compare cells are missing paper {paper_id}"
        for aspect in aspects:
            cell = paper_cells.get(aspect)
            if not isinstance(cell, dict):
                return False, f"compare cell {paper_id}/{aspect} is missing"
            if cell.get("status") not in {"found", "not_reported"}:
                return False, "compare cell status is invalid"
            if cell["status"] == "found" and not cell.get("value"):
                return False, "found compare cell has no value"
    return True, ""


def _subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    pythonpath = [str(ROOT), str(ROOT / "backend")]
    existing = env.get("PYTHONPATH")
    if existing:
        pythonpath.append(existing)
    env["PYTHONPATH"] = os.pathsep.join(pythonpath)
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


async def _call(
    client: Client,
    name: str,
    arguments: dict[str, Any],
    validator: Callable[[Any], tuple[bool, str]],
    timeout: float,
) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        result = await asyncio.wait_for(client.call_tool(name, arguments), timeout=timeout)
    except Exception as exc:
        return {
            "tool": name,
            "status": "error",
            "schema_valid": False,
            "passed": False,
            "detail": str(exc)[:500],
            "seconds": round(time.perf_counter() - started, 3),
        }
    payload = _payload(result)
    envelope_ok, envelope_detail = _envelope_valid(payload)
    schema_ok = False
    detail = envelope_detail
    status = payload.get("status") if isinstance(payload, dict) else "invalid"
    if envelope_ok and status != "error":
        schema_ok, detail = validator(payload.get("data"))
    elif envelope_ok:
        detail = (payload.get("error") or {}).get("message", "tool returned an error")
    passed = schema_ok and status in {"ok", "partial"}
    return {
        "tool": name,
        "status": status,
        "schema_valid": bool(schema_ok),
        "passed": bool(passed),
        "detail": detail,
        "warnings": payload.get("warnings", []) if isinstance(payload, dict) else [],
        "seconds": round(time.perf_counter() - started, 3),
    }


async def run_mcp_tool_suite(
    *,
    paper_ids: list[str],
    arxiv_ids: list[str],
    search_query: str,
    timeout: float = 180.0,
) -> dict[str, Any]:
    """Launch the MCP server and exercise all tools once."""
    if not paper_ids:
        return {
            "status": "not_run",
            "reason": "no resolved papers",
            "expected_tools": list(EXPECTED_TOOLS),
            "calls": [],
            "passed": 0,
            "total": len(EXPECTED_TOOLS),
            "pass_rate": None,
        }

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server.server"],
        env=_subprocess_env(),
        cwd=str(ROOT),
    )
    calls: list[dict[str, Any]] = []
    listed: list[str] = []
    try:
        async with Client(params) as client:
            tools = await client.list_tools()
            listed = sorted(tool.name for tool in tools.tools)
            missing = [name for name in EXPECTED_TOOLS if name not in listed]

            calls.append(
                await _call(
                    client,
                    "search_papers",
                    {"query": search_query, "limit": 3},
                    _search_valid,
                    timeout,
                )
            )
            calls.append(
                await _call(
                    client,
                    "get_paper",
                    {"paper_id": arxiv_ids[0]},
                    _paper_valid,
                    timeout,
                )
            )
            calls.append(
                await _call(
                    client,
                    "read_paper",
                    {"paper_id": paper_ids[0], "sections": ["abstract"]},
                    _read_valid,
                    timeout,
                )
            )
            calls.append(
                await _call(
                    client,
                    "summarize_paper",
                    {"paper_id": paper_ids[0], "mode": "skim"},
                    _summary_valid,
                    timeout,
                )
            )
            calls.append(
                await _call(
                    client,
                    "extract_methodology",
                    {"paper_id": paper_ids[0]},
                    _methodology_valid,
                    timeout,
                )
            )
            calls.append(
                await _call(
                    client,
                    "extract_results",
                    {"paper_id": paper_ids[0]},
                    _results_valid,
                    timeout,
                )
            )
            calls.append(
                await _call(
                    client,
                    "ask_paper",
                    {
                        "paper_id": paper_ids[0],
                        "question": "What is the main contribution of this paper?",
                    },
                    _answer_valid,
                    timeout,
                )
            )
            calls.append(
                await _call(
                    client,
                    "compare_papers",
                    {
                        "paper_ids": paper_ids[:2],
                        "aspects": ["architecture", "dataset", "results"],
                    },
                    _compare_valid,
                    timeout,
                )
            )
    except Exception as exc:
        return {
            "status": "not_run",
            "reason": f"MCP session failed: {exc}"[:500],
            "expected_tools": list(EXPECTED_TOOLS),
            "listed_tools": listed,
            "missing_tools": list(EXPECTED_TOOLS),
            "calls": calls,
            "passed": 0,
            "total": len(EXPECTED_TOOLS),
            "pass_rate": None,
        }

    missing = [name for name in EXPECTED_TOOLS if name not in listed]
    passed = sum(1 for call in calls if call["passed"])
    total = len(EXPECTED_TOOLS)
    return {
        "status": "computed" if passed == total else "partial",
        "expected_tools": list(EXPECTED_TOOLS),
        "listed_tools": listed,
        "missing_tools": missing,
        "calls": calls,
        "passed": passed,
        "total": total,
        "pass_rate": passed / total,
    }
