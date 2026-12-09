"""Choose the configured provider and expose contract-valid camelCase analysis."""

from typing import Any

from app.config import Settings
from app.providers.chat_completions import ChatCompletionsProvider
from app.providers.fallback import fallback_warnings, run_with_fallback
from app.providers.mock import MockProvider


class AnalysisResult(dict[str, Any]):
    """Keep provider provenance outside the unchanged v1 analysis JSON contract."""

    def __init__(self, values: dict[str, Any], analysis_mode: str) -> None:
        super().__init__(values)
        self.analysis_mode = analysis_mode


async def analyze(
    task: dict[str, Any],
    templates: list[dict[str, Any]],
    selected_template: dict[str, Any] | None,
    settings: Settings,
) -> AnalysisResult:
    if settings.llm_mode == "mock":
        result = await MockProvider().analyze(task, templates, selected_template, settings)
        return AnalysisResult(result, "mock")

    result, notice = await run_with_fallback(
        settings,
        lambda: ChatCompletionsProvider().analyze(task, templates, selected_template, settings),
        lambda: MockProvider().analyze(task, templates, selected_template, settings),
    )
    if notice is not None:
        result = {**result, "warnings": fallback_warnings(result["warnings"], notice)}
    return AnalysisResult(result, "mock" if notice is not None else "real")
