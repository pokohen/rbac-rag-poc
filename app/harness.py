"""하네스: 검색과 LLM을 어떤 순서로, 몇 번까지 부를지 정하는 전체 흐름.

    질문 -> 검색 -> 기준 통과 문서 있음? -예-> 답변
             ^            |아니오
             |      재시도 가능? -아니오-> "답을 찾지 못했습니다"
             |            |예
             +---- LLM이 질문 다시 쓰기

분기와 횟수 제한은 LLM에게 맡기지 않고 코드로 정합니다.
"""

from dataclasses import dataclass

from app import llm
from app.documents import Chunk
from app.history import Message
from app.search import search
from app.users import Level

# 관련도(0~1) 기준. 예시 문서와 질문 38개로 재 보니, 답이 있으면 대체로 0.04 이상이고 무관하면 0.01 미만이었습니다.
# 문서나 리랭크 모델을 바꾸면 다시 재서 정해야 합니다.
THRESHOLD = 0.03
MAX_REWRITES = 2
NOT_FOUND = "답을 찾지 못했습니다."


@dataclass(frozen=True)
class Result:
    answer: str
    answered_by: str  # "llm", "sources"(근거를 그대로 이어 붙임), "none"(못 찾음)
    chunks: list[Chunk]
    searched: list[str]  # 실제로 검색한 질문들. 첫 번째가 원래 질문입니다.


def run(
    question: str, level: Level, history: list[Message], api_key: str | None
) -> Result:
    """api_key는 질문한 사람의 Claude 키입니다. 없으면 LLM 없이 근거만 보여줍니다."""
    searched = [question]
    while True:
        # 기준 통과 문서 있음?
        chunks = [c for score, c in search(searched[-1], level) if score >= THRESHOLD]
        if chunks:
            answer = llm.write_answer(api_key, question, searched[-1], chunks)
            if answer:
                return Result(answer, "llm", chunks, searched)
            return Result("\n".join(c.text for c in chunks), "sources", chunks, searched)

        # 재시도 가능? 권한이 없어 못 찾은 것과 정말 없는 것을 구분해 알리지 않습니다.
        if len(searched) > MAX_REWRITES:
            return Result(NOT_FOUND, "none", [], searched)
        rewritten = llm.rewrite_question(api_key, question, searched, history)
        if rewritten is None or rewritten in searched:
            return Result(NOT_FOUND, "none", [], searched)
        searched.append(rewritten)
