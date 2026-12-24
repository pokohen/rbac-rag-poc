"""찾은 근거로 답변 만들기. API 키가 있으면 Claude를 쓰고, 없으면 근거를 그대로 이어 붙입니다.

LLM이 받는 것은 이미 권한이 확인된 청크뿐입니다.
그래서 프롬프트를 어떻게 조작해도, 받은 적 없는 상위 문서는 새어 나올 수 없습니다.
"""

import logging
import os

import anthropic

from app.documents import Chunk

MODEL = "claude-opus-5-6"
SYSTEM_PROMPT = (
    "사내 문서 질의응답 도우미입니다. <sources> 안의 근거만 사용해 한국어로 짧게 답하세요. "
    "근거에 없는 내용은 추측하지 말고 근거에서 찾을 수 없다고 말하세요. "
    "마크다운 기호 없이 일반 텍스트로 쓰세요."
)

logger = logging.getLogger("uvicorn.error")

# 키가 없으면 None. 이때는 LLM 없이 동작합니다.
client = (
    anthropic.Anthropic(timeout=30, max_retries=1)
    if os.environ.get("ANTHROPIC_API_KEY")
    else None
)


def write_answer(question: str, chunks: list[Chunk]) -> tuple[str, str]:
    """(답변, 답변을 만든 방식)을 돌려줍니다. 방식은 "llm" 또는 "sources"입니다."""
    if not chunks:
        return "관련 내용을 찾지 못했습니다.", "sources"
    if client is not None:
        answer = ask_claude(question, chunks)
        if answer:
            return answer, "llm"
    return "\n".join(chunk.text for chunk in chunks), "sources"


def ask_claude(question: str, chunks: list[Chunk]) -> str | None:
    """실패하면 None. 자세한 원인은 사용자에게 보이지 않고 서버 로그에만 남깁니다."""
    sources = "\n".join(chunk.text for chunk in chunks)
    try:
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            output_config={"effort": "low"},  # 짧은 요약이라 깊은 추론이 필요 없습니다.
            system=SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": f"<sources>\n{sources}\n</sources>\n\n질문: {question}",
                }
            ],
            # 안전 필터가 거절하면 서버가 다른 모델로 한 번 더 시도합니다.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.APIStatusError as error:
        logger.warning("Claude 호출 실패: HTTP %s %s", error.status_code, error.type)
        return None
    except anthropic.APIConnectionError:
        logger.warning("Claude 호출 실패: 연결 오류 또는 시간 초과")
        return None
    if response.stop_reason != "end_turn":
        logger.warning("Claude 답변을 쓰지 않음: stop_reason=%s", response.stop_reason)
        return None
    return "".join(block.text for block in response.content if block.type == "text")
