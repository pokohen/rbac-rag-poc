"""기초화장품의 종류와 바르는 순서 문서. "세럼이 뭐야?", "뭐부터 발라?"에 답하는 근거로 씁니다.

피부과 단체와 병원의 안내, 정부 자료를 읽고 직접 요약했습니다. 의학적 조언이 아닙니다.
- 세럼, 앰플 같은 이름은 회사마다 다르게 씁니다. 그래서 이름보다 제형(묽은지 되직한지)을 함께 설명합니다.
- 로션과 에멀전의 차이, 토너패드의 순서는 딱 맞는 자료를 찾지 못했습니다. 제형과 일반 원칙에서 이끌어 냈다고 적었습니다.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Guide:
    id: str
    name: str
    what: str  # 무엇이고 무엇이 다른지. 화면에 그대로 나올 수 있어 존댓말로 씁니다.
    tip: str  # 쓰는 방법과 주의할 점
    sources: tuple[str, ...]
    step: int | None = None  # 바르는 순서. 작은 것부터. 순서와 상관없는 문서는 None
    tag: str = ""  # 순서 옆에 붙일 표시. 쓰는 때나 "선택"(꼭 필요하지 않음)


CHECKED_AT = "2026-12-26"

AAD = "https://www.aad.org/public/everyday-care/"  # 미국피부과학회
CLINIC = "https://health.clevelandclinic.org/"  # 클리블랜드 클리닉
ORDER = CLINIC + "proper-skin-care-product-order"
ORDER_AAD = AAD + "skin-care-basics/care/apply-skin-care-certain-order"
SHAVING = AAD + "skin-care-basics/hair/how-to-shave"
INGROWN = "https://www.nhs.uk/conditions/ingrown-hairs/"  # 영국 국민보건서비스(NHS)
SUNSCREEN = AAD + "sun-protection/shade-clothing-sunscreen/how-to-apply-sunscreen"
EXFOLIATE_AAD = AAD + "skin-care-secrets/routine/safely-exfoliate-at-home"
EXFOLIATE = CLINIC + "how-to-exfoliate"
TONER = CLINIC + "what-does-toner-do"
MOISTURIZER = CLINIC + "how-to-choose-the-best-moisturizer-for-your-dry-skin"
KOREAN = CLINIC + "korean-skincare-routine"
FORMULATIONS = "https://dermnetnz.org/topics/topical-formulations"  # 뉴질랜드 피부과 자료 DermNet
# 화장품의 유형 목록 (법제처 찾기쉬운 생활법령정보)
KOREAN_LAW = "https://www.easylaw.go.kr/CSA/template/hwp/csm/1301/1-1-1-8/parsed/content.view.html"
SERUM_NEWS = "https://kormedi.com/2773701/"  # 건강 기사. 에센스, 세럼, 앰플을 견준 공공 자료는 찾지 못했습니다.

GUIDES = [
    Guide(
        "order", "바르는 순서의 원칙",
        "묽고 가벼운 것부터 되직하고 무거운 것 순서로 발라요. 되직한 크림을 먼저 바르면 묽은 세럼이 잘 스며들지 못해요.",
        "꼭 필요한 것은 세안, 보습제, 아침의 선크림이에요. 나머지는 선택이고, 제품을 너무 많이 쓰면 피부가 자극받을 수 있어요.",
        (ORDER, ORDER_AAD),
    ),
    Guide(
        "new-product", "새 제품을 쓰기 시작할 때",
        "팔 안쪽처럼 작은 부위에 하루 두 번씩 7~10일 발라 보고, 괜찮으면 얼굴에 쓰세요.",
        "여러 개를 한꺼번에 시작하면 무엇이 맞고 무엇이 안 맞는지 알 수 없어요. 자극이 생기면 바로 씻어 내고 다시 쓰지 마세요.",
        (AAD + "skin-care-secrets/prevent-skin-problems/test-skin-care-products", KOREAN),
    ),
    Guide(
        "names", "제품 이름이 헷갈리는 이유",
        "비슷한 제형도 회사에 따라 로션, 젤, 크림처럼 다른 이름으로 불러요. 정부의 화장품 유형 목록은 '에센스, 오일'과 '로션, 크림'을 각각 한 항목으로 묶고, 세럼과 앰플은 따로 적지 않아요.",
        "이름보다 묽은지 되직한지를 보고 고르면 쉬워요.",
        (FORMULATIONS, KOREAN_LAW),
    ),
    Guide(
        "cleansing", "클렌징(세안제)",
        "얼굴의 먼지, 노폐물, 화장을 씻어 내는 제품이에요. 그다음에 바르는 제품을 위해 가장 먼저 써요.",
        "순한 제품으로 손을 써서 부드럽게 씻고 톡톡 두드려 말리세요. 두 번 세안하는 것은 오히려 해롭다는 피부과 의사의 의견이 있어요. "
        "미셀라 워터(클렌징 워터)는 순한 세안제로, 거의 모든 피부 타입에 쓸 수 있어요.",
        (ORDER, ORDER_AAD, CLINIC + "what-is-micellar-water"),
        1, "아침·저녁",
    ),
    Guide(
        "medicine", "바르는 약",
        "피부에 바르는 약이나 여드름 약이 있다면 세안 바로 다음, 다른 화장품보다 먼저 발라요.",
        "처방받은 약은 의사나 약사가 알려 준 방법이 먼저예요.",
        (ORDER_AAD, SUNSCREEN),
        2,
    ),
    Guide(
        "toner", "토너(스킨)",
        "세안한 뒤 보습제를 바르기 전에 쓰는, 물처럼 묽은 제품이에요. 화장수라고도 해요.",
        "꼭 써야 하는 것은 아니에요. 민감하면 자극되거나 건조해질 수 있어요. 각질을 정리하는 산 성분이 든 토너는 하루걸러 한 번부터 시작하세요.",
        (TONER, ORDER, KOREAN_LAW),
        3, "선택",
    ),
    Guide(
        "toner-pad", "토너패드",
        "토너를 적신 패드예요. 토너처럼 세안한 뒤, 세럼이나 크림보다 먼저 쓰면 돼요.",
        "각질을 정리하는 패드라면 얼굴 각질 제거는 일주일에 한두 번이 권장된다는 점을 참고하고, 민감하거나 건조하면 더 줄이세요. "
        "지나치면 붉어지고 자극될 수 있어요. 레티노이드와 함께 쓰면 더 건조해질 수 있고, 상처가 있거나 햇볕에 탄 피부에는 쓰지 마세요. "
        "토너패드만 다룬 자료는 찾지 못해 토너와 각질 제거 안내에서 이끌어 낸 내용이에요.",
        (TONER, EXFOLIATE, EXFOLIATE_AAD),
        4, "선택",
    ),
    Guide(
        "essence", "에센스",
        "토너보다 뒤, 크림보다 앞에 쓰는 비교적 가벼운 제품이에요. 세럼보다 유효 성분의 농도가 낮은 편이라고 하지만, 회사마다 이름을 다르게 써서 세럼과 거의 같을 수 있어요.",
        "에센스, 세럼, 앰플을 모두 바를 필요는 없어요. 하나만 골라도 돼요.",
        (SERUM_NEWS, ORDER, KOREAN_LAW),
        5, "선택",
    ),
    Guide(
        "serum", "세럼",
        "비타민 C 같은 유효 성분을 에센스보다 진하게 담았다고 알려진 묽은 제품이에요. 수분을 가두는 로션이나 크림과는 하는 일이 달라서, 세럼을 바른 뒤에 보습제를 발라요.",
        "한 번에 한 가지만 쓰는 것이 좋다는 피부과 의사의 의견이 있어요. 저녁에 레티놀 제품을 쓴다면 세럼 대신 그 순서에 바르세요.",
        (ORDER, SERUM_NEWS),
        6, "선택",
    ),
    Guide(
        "ampoule", "앰플",
        "에센스와 세럼보다 한 단계 더 진하게 만들었다고 알려진 제품이에요. 농도를 정한 공식 기준은 찾지 못했고, 회사마다 이름을 다르게 써요.",
        "세럼과 같은 순서에, 세럼 대신 써도 돼요.",
        (SERUM_NEWS, KOREAN_LAW, ORDER),
        7, "선택",
    ),
    Guide(
        "retinol", "레티놀 제품",
        "비타민 A 계열 성분이 든 제품이에요. 햇빛을 받으면 자극이 될 수 있어 저녁에 세럼 대신 발라요.",
        "완두콩만큼만 쓰고, 건조해질 수 있으니 바로 다음에 보습제를 바르세요. 각질 제거와 함께 하면 더 건조해질 수 있어요. 임신 중이거나 준비 중이면 피하세요.",
        (ORDER, EXFOLIATE_AAD, "https://www.aad.org/public/everyday-care/skin-care-secrets/anti-aging/retinoid-retinol"),
        8, "저녁·선택",
    ),
    Guide(
        "eye-cream", "아이크림",
        "눈가에 바르는 크림이에요. 쓴다면 세럼 다음, 보습제 앞에 발라요.",
        "꼭 필요한 것은 아니에요. 눈가는 민감해서 자극을 줄이려고 아이크림 대신 보습제를 권하는 피부과 의사도 있어요. 힘이 약한 약지로 바르세요.",
        (ORDER, ORDER_AAD),
        9, "선택",
    ),
    Guide(
        "face-oil", "페이스 오일",
        "피부를 덮어 주는 기름 제품이에요. 쓴다면 보습제 바로 앞에 발라요.",
        "꼭 필요한 것은 아니에요. 여드름이 늘 수 있어서, 건조한 피부가 아니라면 권하지 않는다는 피부과 의사의 의견이 있어요.",
        (ORDER,),
        10, "선택",
    ),
    Guide(
        "lotion", "로션",
        "물과 기름을 함께 담은 묽은 보습제예요. 크림보다 물이 많아 가볍게 발려요.",
        "아주 건조한 피부가 아니라면 얼굴에는 젤이나 로션이 대체로 잘 맞아요. 로션과 크림 중 하나만 발라도 돼요.",
        (FORMULATIONS, MOISTURIZER, ORDER),
        11, "아침·저녁",
    ),
    Guide(
        "emulsion", "에멀전",
        "에멀전은 원래 물과 기름을 섞은 것을 뜻하는 말이에요. 화장품 이름으로는 회사마다 다르게 쓰지만, 로션처럼 묽은 보습제라면 로션과 같은 순서에 쓰면 돼요.",
        "로션과 에멀전을 가르는 공식 기준은 찾지 못했어요. 둘 다 바를 필요 없이 하나만 고르세요.",
        (FORMULATIONS, ORDER),
        12, "아침·저녁",
    ),
    Guide(
        "gel", "젤(수분 젤)",
        "피부에 닿으면 녹듯이 묽어지는 가벼운 제형이에요.",
        "아주 건조한 피부가 아니라면 얼굴에는 젤이나 로션이 대체로 잘 맞아요. 보습용이라면 로션이나 크림 대신 그 순서에 바르세요.",
        (FORMULATIONS, MOISTURIZER, ORDER),
        13, "아침·저녁",
    ),
    Guide(
        "cream", "크림",
        "물과 기름을 섞은 되직한 보습제예요. 로션보다 기름 비율이 높고 수분이 날아가지 않게 막아 줘요.",
        "건조한 피부라면 로션보다 크림이 잘 맞을 수 있어요. 보습제는 아침과 저녁에 모두 바르세요.",
        (FORMULATIONS, MOISTURIZER, ORDER),
        14, "아침·저녁",
    ),
    Guide(
        "ointment", "연고·밤",
        "물이 거의 없고 기름이 약 80%인 제형이에요. 끈적이고 번들거려요.",
        "가장 되직하므로 가벼운 제품보다 나중에 발라요. 약이 든 연고라면 의사나 약사의 안내를 따르세요.",
        (FORMULATIONS, ORDER),
    ),
    Guide(
        "all-in-one", "올인원",
        "스킨, 로션, 에센스가 하는 일을 하나로 합쳤다고 소개하는 제품이에요. 세안한 뒤 보습제 자리에 이것 하나만 바르면 돼요.",
        "올인원만 따로 다룬 공공 자료는 찾지 못했어요. 꼭 필요한 것은 세안, 보습제, 아침의 선크림이라는 원칙에서 이끌어 낸 순서예요. "
        "로션이나 크림을 이미 쓰고 있다면 올인원을 더하지 않아도 돼요. 아침에는 선크림을 따로 바르세요.",
        (ORDER, ORDER_AAD),
        15, "아침·저녁",
    ),
    Guide(
        "shaving", "면도하는 방법",
        "샤워한 직후처럼 피부와 털이 촉촉하고 부드러울 때, 셰이빙 젤이나 크림을 바르고 털이 자라는 방향으로 밀어요.",
        "한 번 밀 때마다 날을 헹구고, 날은 5~7번 쓰면 바꾸세요. 너무 바짝 밀지 말고, 면도한 뒤에는 차가운 젖은 수건을 대면 자극을 줄일 수 있어요. "
        "피부가 많이 건조하거나 민감하면 '민감성 피부용'이라고 적힌 셰이빙 제품을 고르세요. 여드름은 밀어 없애려 하지 말고 가볍게 면도하세요. "
        "애프터셰이브를 꼭 발라야 하는지는 자료를 찾지 못했어요.",
        (SHAVING, INGROWN),
    ),
    Guide(
        "sunscreen", "선크림",
        "자외선을 막는 제품이에요. 아침 기초화장의 마지막에, 보습제 다음에 바르고 화장은 그 뒤에 해요.",
        "SPF 30 이상을 고르고, 얼굴에는 검지와 중지 길이만큼(1티스푼 이상) 바르세요. 야외에서는 2시간마다, 수영하거나 땀을 흘린 뒤에는 바로 덧바르세요. 저녁에는 필요 없어요.",
        (SUNSCREEN, ORDER),
        16, "아침",
    ),
    Guide(
        "makeup", "메이크업",
        "화장은 선크림까지 바른 다음, 맨 마지막에 해요.",
        "자외선 차단 표시가 있는 화장품만으로는 보통 충분하지 않으니 선크림을 따로 바르세요.",
        (SUNSCREEN, ORDER),
        17, "아침·선택",
    ),
    Guide(
        "sheet-mask", "마스크팩",
        "매일 쓰는 것이 아니라 가끔 쓰는 제품이에요.",
        "매일 바르는 기본 순서에는 넣지 않아도 돼요.",
        (KOREAN,),
    ),
]
