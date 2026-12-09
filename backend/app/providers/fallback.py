"""Explicit, bounded text-model fallback; never hide business errors or cancellation."""

import asyncio
from collections.abc import Awaitable, Callable

from app.config import Settings
from app.errors import ApiError

FALLBACK_WARNING_PREFIX = "真实模型暂不可用，已自动回退 Mock："
_MODEL_FAILURES = {
    "MODEL_UNAVAILABLE": "连接、权限或模型服务异常。",
    "MODEL_OUTPUT_INVALID": "模型返回内容未通过校验。",
    "PLAN_GENERATION_FAILED": "模型规划失败或结果未通过校验。",
}


async def run_with_fallback[T](
    settings: Settings,
    real_call: Callable[[], Awaitable[T]],
    mock_call: Callable[[], Awaitable[T]],
) -> tuple[T, str | None]:
    if not settings.llm_fallback_to_mock:
        return await real_call(), None
    try:
        return await asyncio.wait_for(
            real_call(), timeout=settings.llm_fallback_timeout_seconds
        ), None
    except TimeoutError:
        reason = f"超过 {settings.llm_fallback_timeout_seconds:g} 秒等待上限。"
    except ApiError as error:
        if error.status_code != 503 or error.code not in _MODEL_FAILURES:
            raise
        # Do not expose exception messages, upstream bodies, addresses, or credentials.
        reason = _MODEL_FAILURES[error.code]
    # Mock keeps its normal validation. Its own error must propagate, not be swallowed.
    result = await mock_call()
    return result, FALLBACK_WARNING_PREFIX + reason + "本次结果由本地规则生成，请核对原文与关键事实。"


def fallback_warnings(existing: list[str], notice: str) -> list[str]:
    """Keep a persistent, truthful notice within the existing20-warning contract."""
    remaining = [item for item in existing if "未调用真实大模型" not in item]
    return list(dict.fromkeys([notice, *remaining]))[:20]
