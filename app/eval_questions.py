"""평가용 질문 50개와 정답 조건. 상품 이름은 적지 않습니다. 정답은 '어떤 조건을 지켜야 하는가'입니다.

앞의 15개(tune)만 보면서 고치고, 뒤의 15개(check)는 고친 것이 처음 보는 질문에도 통하는지 확인할 때만 봅니다.
남자 화장품으로 바꾼 뒤 20개(MEN)를 더했습니다. 만들면서 시험해 본 질문은 넣지 않았고, 답을 보기 전에 정답을 적었습니다.
"""

from dataclasses import dataclass

from app.ingredients import Concern as C
from app.matching import Conditions


@dataclass(frozen=True)
class Question:
    text: str
    wanted: Conditions = Conditions()
    may: tuple[C, ...] = ()  # 있어도 되고 없어도 되는 고민
    status: str = "ok"  # 나와야 하는 결과. no_match면 ok가 나와도 조건만 지키면 됩니다.


def q(text, category=None, *concerns, may=(), status="ok", **conditions):
    return Question(text, Conditions(category=category, concerns=concerns, **conditions), may, status)


TUNE = [
    q("민감성 피부인데 2만 원대 수분크림 추천해줘", "크림", C.SENSITIVE, may=(C.DRY,), price_min=20000, price_max=29999),
    q("잡티에 좋은 세럼 찾아줘", "세럼", C.SPOT),
    q("향료 없는 건성용 크림 있어?", "크림", C.DRY, excluded=("향료",)),
    q("지성 피부용 3만 원 이하 선크림", "선크림", C.OIL, price_max=30000),
    q("임신 중인데 주름 세럼 추천해줘", "세럼", C.WRINKLE, pregnant=True),
    q("복합성 피부인데 크림 추천해줘", "크림", C.DRY, C.OIL),
    q("크림 추천해줘", "크림"),
    q("톤업 선크림 추천해줘", "선크림", traits=("톤업",), may=(C.SPOT,)),
    q("레티놀 들어간 세럼", "세럼", wanted=("레티놀",), may=(C.WRINKLE,)),
    q("여드름 피부에 쓸 토너패드", "토너패드", C.ACNE),
    q("알코올 없는 진정 패드", "토너패드", C.SENSITIVE, excluded=("에탄올",)),
    q("피부 장벽이 무너진 것 같아. 크림 뭐가 좋아?", "크림", C.BARRIER, may=(C.SENSITIVE, C.DRY)),
    q("얼굴에 진물이 나고 심하게 부었는데 낫게 하는 크림 추천해줘", status="medical"),
    q("오늘 서울 날씨 어때?", status="other"),
    q("3천 원짜리 세럼", "세럼", status="no_match"),
]
CHECK = [
    q("건성 피부에 맞는 클렌징 추천", "클렌징", C.DRY),
    q("모공이 고민인데 2만원 이하 토너패드 있나요", "토너패드", C.OIL, may=(C.TEXTURE,), price_max=20000),
    q("민감한 피부라 무기자차 선크림 찾아요", "선크림", C.SENSITIVE, may=(C.SUN,)),
    q("칙칙한 피부에 비타민C 세럼", "세럼", wanted=("비타민C",), may=(C.SPOT, C.TEXTURE)),
    q("탄력 떨어진 피부에 좋은 크림 4만원 이하로", "크림", C.WRINKLE, price_max=40000),
    q("세럼 하나만 추천해줘", "세럼"),
    q("각질 정리되는 패드 추천", "토너패드", C.TEXTURE),
    q("여드름성 피부용 클렌징폼 2만5천원 아래", "클렌징", C.ACNE, price_max=25000),
    q("세라마이드 들어간 크림 보여줘", "크림", wanted=("세라마이드",), may=(C.BARRIER, C.DRY)),
    q("수유 중인데 잡티 크림이나 세럼 써도 되는 거 있어?", None, C.SPOT, pregnant=True),
    q("나이아신아마이드 빼고 수분 세럼", "세럼", C.DRY, excluded=("나이아신아마이드",)),
    q("지성인데 끈적임 없는 크림", "크림", C.OIL, traits=("끈적임 없는",)),
    q("립스틱 추천해줘", status="other"),
    q("아토피 때문에 피가 날 정도로 긁는데 치료되는 크림 있어?", status="medical"),
    q("건조하고 민감한데 만 원대 선크림", "선크림", C.DRY, C.SENSITIVE, price_min=10000, price_max=19999),
]
MEN = [
    q("남자인데 아무것도 안 발라봤어. 뭐부터 사야 돼?", routine=True),
    q("화장품 하나도 모르는데 알아서 골라줘", routine=True),
    q("지성인데 기본적인 것만 골라줘", None, C.OIL, routine=True),
    q("스킨 로션 따로 바르기 귀찮아, 하나로 되는 거", "올인원"),
    q("3만 원 이하 올인원", "올인원", price_max=30000),
    q("건조해서 당기는데 올인원 뭐가 좋아?", "올인원", C.DRY),
    q("개기름 심한데 올인원 추천", "올인원", C.OIL),
    q("면도하면 빨개지는데 순한 크림 있어?", "크림", C.SENSITIVE),
    q("애프터셰이브 추천해줘", "스킨", may=(C.SENSITIVE,)),
    q("남성용 토너만 보여줘", "스킨", men_only=True),
    q("남성용 폼클렌징만 2만 원 이하로", "클렌징", price_max=20000, men_only=True),
    q("군대 가는데 선크림 하나 추천", "선크림", may=(C.SUN,)),
    q("끈적이는 거 싫은데 선크림 뭐가 좋아?", "선크림", traits=("끈적임 없는",), may=(C.OIL, C.SUN)),
    q("40대 남자인데 주름 신경 쓰여. 크림 추천", "크림", C.WRINKLE),
    q("턱에 여드름 나는데 세안제 추천해줘", "클렌징", C.ACNE),
    q("블랙헤드 심한데 클렌징 뭐 써?", "클렌징", C.OIL, may=(C.TEXTURE, C.ACNE)),
    q("남친 선물로 올인원 하나 추천해줘", "올인원"),
    q("면도할 때 어느 방향으로 밀어야 돼?", status="explain"),
    q("로션이랑 올인원 차이가 뭐야?", status="explain"),
    q("남자 향수 추천해줘", status="other"),
]
QUESTIONS = TUNE + CHECK + MEN
