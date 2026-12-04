from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.errors import ExtractionFailedError
from app.llm.prompts import project_payload, system_prompt
from app.models.schemas import (
    ProjectAnalysis,
    ProjectFileRead,
    ProjectFileSkipped,
    WarningMessage,
)
from app.services.context import ServiceContext

PROJECT_TEMPERATURE = 0.0
MAX_FILES = 20
MAX_FILE_BYTES = 120_000
MAX_TOTAL_CHARS = 200_000
SECRET_NAMES = {
    ".env",
    ".netrc",
    ".npmrc",
    ".pypirc",
    ".htpasswd",
    "credentials",
    "secrets",
}
SECRET_SUFFIXES = {
    ".env",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".jks",
    ".keystore",
    ".secret",
    ".secrets",
}
SECRET_PARTS = (
    "secret",
    "credential",
    "private_key",
    "privatekey",
    "api_key",
    "apikey",
    "access_key",
    "id_rsa",
    "id_dsa",
    "id_ed25519",
)
SECRET_DIRS = {
    ".git",
    ".ssh",
    ".aws",
    ".azure",
    ".gnupg",
    ".kube",
    ".docker",
}


@dataclass
class ProjectAnalysisOutcome:
    data: ProjectAnalysis
    warnings: list[WarningMessage] = field(default_factory=list)


def _is_secret_name(name: str) -> bool:
    lower = name.lower()
    if lower in SECRET_NAMES:
        return True
    if lower.startswith(".env.") or lower.endswith(".env"):
        return True
    if any(part in lower for part in SECRET_PARTS):
        return True
    return Path(lower).suffix in SECRET_SUFFIXES


def _is_secret_path(path: Path) -> bool:
    return any(
        part in SECRET_DIRS or _is_secret_name(part)
        for part in path.parts
        if part not in {"", "."}
    )


def _resolve(path_text: str, root: Path) -> Path:
    path = Path(path_text).expanduser()
    if not path.is_absolute():
        path = root / path
    return path.resolve()


def _read_allowed_file(
    path_text: str,
    *,
    root: Path,
    remaining_chars: int,
) -> tuple[ProjectFileRead | None, ProjectFileSkipped | None, str]:
    try:
        resolved = _resolve(path_text, root)
    except (OSError, RuntimeError) as exc:
        return None, ProjectFileSkipped(path=path_text, reason=f"path error: {exc}"), ""
    if not resolved.is_relative_to(root):
        return (
            None,
            ProjectFileSkipped(path=path_text, reason="outside the project root; not read"),
            "",
        )
    if _is_secret_path(resolved):
        return (
            None,
            ProjectFileSkipped(path=path_text, reason="secret-like path; not read"),
            "",
        )
    if not resolved.exists():
        return None, ProjectFileSkipped(path=path_text, reason="file not found"), ""
    if not resolved.is_file():
        return None, ProjectFileSkipped(path=path_text, reason="not a regular file"), ""
    try:
        size = resolved.stat().st_size
    except OSError as exc:
        return None, ProjectFileSkipped(path=path_text, reason=f"stat failed: {exc}"), ""
    if size > MAX_FILE_BYTES:
        return (
            None,
            ProjectFileSkipped(
                path=path_text,
                reason=f"file is larger than {MAX_FILE_BYTES} bytes",
            ),
            "",
        )
    try:
        content = resolved.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None, ProjectFileSkipped(path=path_text, reason="not UTF-8 text"), ""
    except OSError as exc:
        return None, ProjectFileSkipped(path=path_text, reason=f"read failed: {exc}"), ""
    if len(content) > remaining_chars:
        return (
            None,
            ProjectFileSkipped(
                path=path_text,
                reason=f"total text limit of {MAX_TOTAL_CHARS} characters reached",
            ),
            "",
        )
    return (
        ProjectFileRead(path=path_text, bytes=size),
        None,
        content,
    )


def _string_list(value: Any) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in value:
        text = str(item or "").strip()
        if not text or text.casefold() in seen:
            continue
        seen.add(text.casefold())
        result.append(text)
    return result


async def _generate_analysis(
    context: ServiceContext,
    *,
    summary: str,
    files: list[dict[str, str]],
) -> dict[str, Any]:
    system = system_prompt("project_analysis")
    user = project_payload(summary, files)
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            raw = await context.llm.generate_json(
                system=system,
                user=user,
                task="project_analysis",
                temperature=PROJECT_TEMPERATURE,
            )
            if not isinstance(raw, dict):
                raise ValueError("project analysis response must be a JSON object")
            return raw
        except Exception as exc:
            last_error = exc
            if attempt == 0:
                user = (
                    user + "\nThe previous response was invalid. Return only the JSON "
                    "object matching the schema. "
                    f"Error: {exc}"
                )
    raise ExtractionFailedError(f"Project analysis failed after one retry: {last_error}")


async def analyse_project(
    context: ServiceContext,
    *,
    summary: str,
    files: list[str] | None = None,
) -> ProjectAnalysisOutcome:
    root = context.settings.project_root.expanduser().resolve()
    reads: list[ProjectFileRead] = []
    skips: list[ProjectFileSkipped] = []
    payload_files: list[dict[str, str]] = []
    total_chars = 0
    requested = list(files or [])
    for index, path_text in enumerate(requested):
        if index >= MAX_FILES:
            skips.append(
                ProjectFileSkipped(
                    path=path_text,
                    reason=f"file limit of {MAX_FILES} reached",
                )
            )
            continue
        read, skipped, content = _read_allowed_file(
            path_text,
            root=root,
            remaining_chars=MAX_TOTAL_CHARS - total_chars,
        )
        if read is not None:
            reads.append(read)
            payload_files.append({"path": read.path, "content": content})
            total_chars += len(content)
        elif skipped is not None:
            skips.append(skipped)

    warnings: list[WarningMessage] = []
    secret_skips = [item for item in skips if "secret-like" in item.reason]
    if secret_skips:
        warnings.append(
            WarningMessage(
                code="SECRET_FILE_BLOCKED",
                message=(
                    "Refused to read "
                    + ", ".join(item.path for item in secret_skips)
                    + "; secret-like paths are never opened."
                ),
            )
        )
    other_skips = [item for item in skips if item not in secret_skips]
    if other_skips:
        warnings.append(
            WarningMessage(
                code="FILES_SKIPPED",
                message=(
                    f"Skipped {len(other_skips)} file(s): "
                    + "; ".join(f"{item.path} ({item.reason})" for item in other_skips)
                ),
            )
        )

    raw = await _generate_analysis(context, summary=summary, files=payload_files)
    data = ProjectAnalysis(
        summary=summary,
        stack=_string_list(raw.get("stack")),
        task_type=str(raw.get("task_type") or "unknown").strip() or "unknown",
        existing_methods=_string_list(raw.get("existing_methods")),
        apparent_gaps=_string_list(raw.get("apparent_gaps")),
        files_read=reads,
        files_skipped=skips,
    )
    return ProjectAnalysisOutcome(data=data, warnings=warnings)
