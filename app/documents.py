"""검색 대상 문서. 전부 지어낸 가상의 내용이며 실제 회사나 인물과 무관합니다.

등급은 문서가 아니라 '청크'마다 붙습니다. 그래서 한 문서 안에 등급이 섞일 수 있습니다.
ID에 순번(bonus-1, bonus-2...)을 쓰지 않은 이유: 번호가 비면 숨은 청크가 있다는 걸 눈치챌 수 있습니다.
"""

from dataclasses import dataclass

from app.users import Level


@dataclass(frozen=True)
class Chunk:
    id: str
    doc_id: str
    required_level: Level
    text: str


CHUNKS = [
    # 한 문서에 세 등급이 섞인 예
    Chunk("bonus-payday", "bonus-guide", Level.STAFF,
          "성과급 지급 기준: 성과급은 매년 2월 급여일에 함께 지급한다."),
    Chunk("bonus-team-split", "bonus-guide", Level.LEAD,
          "성과급 지급 기준(팀장용): 팀장은 팀 성과급의 20%를 팀원 기여도에 따라 조정할 수 있다."),
    Chunk("bonus-total-budget", "bonus-guide", Level.EXEC,
          "성과급 지급 기준(임원용): 올해 성과급 총예산은 가상화폐 단위로 7,777 별코인이다."),
    # 문서 전체가 한 등급인 예
    Chunk("vacation-request", "vacation-guide", Level.STAFF,
          "휴가 신청: 휴가는 사흘 전까지 사내 게시판에서 신청한다."),
    Chunk("review-schedule", "review-guide", Level.LEAD,
          "인사 평가 일정: 팀장은 11월 말까지 팀원 평가를 제출한다."),
    Chunk("reorg-plan", "reorg-plan", Level.EXEC,
          "조직 개편 계획: 내년 봄에 달빛팀과 구름팀을 하나로 합친다."),
]
