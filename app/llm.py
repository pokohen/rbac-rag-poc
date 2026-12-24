"""Claude에게 시키는 두 가지 일: 답변 쓰기, 질문 다시 쓰기.

LLM이 받는 문서와 대화는 이미 권한이 확인된 것뿐입니다.
그래서 프롬프트를 어떻게 조작해도, 받은 적 없는 상위 문서는 새어 나올 수 없습니다.
"""

import logging

import anthropic

from app.documents import Chunk
from app.history import Message

MODEL = "claude-opus-5-6"

ANSWER_RULES = (
    "사내 문서 질의응답 도우미입니다. <sources> 안의 근거만 사용해 한국어로 짧게 답하세요. "
    "근거에 없는 내용은 추측하지 말고 근거에서 찾을 수 없다고 말하세요. "
    "마크다운 기호 없이 일반 텍스트로 쓰세요."
)
REWRITE_RULES = (
    "사내 문서 검색이 실패한 질문을, 검색이 잘되도록 다시 쓰는 역할입니다. "
    "질문에 답하지 말고, 다시 쓴 한국어 질문 한 문장만 출력하세요. "
    "'그건', '거기'처럼 앞 대화를 가리키는 말은 <conversation>을 보고 구체적으로 바꾸세요. "
    "짧고 쉬운 말로 쓰고, 핵심 낱말은 더 흔하고 넓은 뜻의 한 낱말로 바꾸세요. "
    "비슷한 말을 나란히 늘어놓지 마세요. "
    "원래 질문의 뜻을 바꾸거나 새로운 사실을 덧붙이지 마세요. "
    "<already_tried>에 있는 질문과는 다른 표현을 쓰세요."
)

logger = logging.getLogger("uvicorn.error")


def new_client(api_key: str) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=api_key, timeout=30, max_retries=1)


def key_works(api_key: str) -> bool:
    """모델 목록을 조회해 키가 맞는지 확인합니다. 요금이 나오지 않습니다."""
    try:
        with new_client(api_key) as client:
            client.models.list(limit=1)
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        return False
    return True


def write_answer(
    api_key: str | None, question: str, searched: str, chunks: list[Chunk]
) -> str | None:
    """프롬프트: 답변 규칙 / 컨텍스트: 문서 + 질문"""
    sources = "\n".join(chunk.text for chunk in chunks)
    context = f"<sources>\n{sources}\n</sources>\n\n질문: {question}"
    if searched != question:
        context += f"\n(풀어 쓴 질문: {searched})"
    return ask_claude(api_key, ANSWER_RULES, context)


def rewrite_question(
    api_key: str | None, question: str, tried: list[str], history: list[Message]
) -> str | None:
    """프롬프트: 재작성 규칙 / 컨텍스트: 대화 + 질문"""
    conversation = "\n".join(f"사용자: {m.question}\n도우미: {m.answer}" for m in history)
    return ask_claude(
        api_key,
        REWRITE_RULES,
        f"<conversation>\n{conversation}\n</conversation>\n\n"
        f"<already_tried>\n{'\n'.join(tried)}\n</already_tried>\n\n질문: {question}",
    )


def ask_claude(api_key: str | None, rules: str, context: str) -> str | None:
    """키가 없거나 실패하면 None. 자세한 원인은 사용자에게 보이지 않고 서버 로그에만 남깁니다."""
    if api_key is None:
        return None
    try:
        with new_client(api_key) as client:
            response = client.beta.messages.create(
                model=MODEL,
                max_tokens=16000,
                output_config={"effort": "low"},  # 짧은 글이라 깊은 추론이 필요 없습니다.
                system=rules,
                messages=[{"role": "user", "content": context}],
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
    text = "".join(block.text for block in response.content if block.type == "text")
    return text.strip() or None
