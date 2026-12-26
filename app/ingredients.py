"""화장품 성분 문서. 상품을 추천할 때 "왜 맞는지" 설명하는 근거로 씁니다.

공개된 논문 초록, 공공기관 안내, 식약처 고시를 읽고 직접 요약했습니다. 의학적 조언이 아닙니다.
- 성분이 들어 있다고 꼭 효과가 있는 것은 아닙니다. 함량은 대부분 공개되지 않습니다.
- helps가 비어 있으면 도움이 된다는 근거를 찾지 못했거나, 주의할 점만 적은 성분입니다.
"""

import re
from dataclasses import dataclass
from enum import StrEnum


class Concern(StrEnum):
    """피부 고민. 질문에서 뽑은 고민과 성분을 이 이름으로 맞춰 봅니다."""

    DRY = "건조"
    BARRIER = "장벽"
    SENSITIVE = "민감"
    SPOT = "잡티"
    WRINKLE = "주름"
    OIL = "피지"
    ACNE = "여드름성"
    TEXTURE = "각질"
    SUN = "자외선"


class Evidence(StrEnum):
    STRONG = "충분"  # 사람 대상 연구를 모은 자료나 공공기관 안내가 있거나, 식약처 고시에 실린 성분
    SOME = "보통"  # 사람 대상 연구가 있지만 적거나 결과가 엇갈림
    WEAK = "부족"  # 주로 실험실·동물 연구이거나, 효과를 확인할 자료를 찾지 못함


@dataclass(frozen=True)
class Ingredient:
    id: str
    name: str
    aliases: tuple[str, ...]  # 상품 정보에 적히는 여러 이름. 이 이름으로 성분을 찾습니다.
    helps: tuple[Concern, ...]
    does: str
    caution: str
    evidence: Evidence
    sources: tuple[str, ...]
    caution_for: tuple[Concern, ...] = ()  # 이런 고민이 있으면 조심할 성분
    avoid_in_pregnancy: bool = False
    # 이 함량이면 식약처가 기능성화장품 심사 자료 일부를 면제합니다(고시 별표 4). 상품의 실제 함량이 아닙니다.
    notified_amount: str = ""
    rinse_off_only: bool = False  # 근거가 씻어내는 제품에만 있음. 크림이나 패드에서는 도움이 된다고 하지 않습니다.


CHECKED_AT = "2026-12-26"

# 「기능성화장품 심사에 관한 규정」 별표 4. 2025년 12월 개정 전 판입니다.
# 개정 내용은 제형(고형제)과 염모제에 관한 것으로 보도됐습니다: https://cosmorning.com/mobile/article.html?no=51895
MFDS = "https://www.law.go.kr/LSW//flDownload.do?flSeq=133405543&bylClsCd=200201"
MOISTURIZERS = "https://www.ncbi.nlm.nih.gov/books/NBK545171/"


def pubmed(number: int) -> str:
    return f"https://pubmed.ncbi.nlm.nih.gov/{number}/"


def pmc(number: int) -> str:
    return f"https://pmc.ncbi.nlm.nih.gov/articles/PMC{number}/"


C, E = Concern, Evidence

INGREDIENTS = [
    # 보습
    Ingredient(
        "glycerin", "글리세린", ("글리세린", "glycerin", "글리세롤"),
        (C.DRY,),
        "물을 끌어당겨 피부를 촉촉하게 한다. 보습제에 가장 흔히 쓰인다.",
        "수분을 가두는 성분 없이 혼자 쓰면 오히려 건조해질 수 있어 크림과 함께 쓰는 편이 좋다.",
        E.STRONG, (MOISTURIZERS,),
    ),
    Ingredient(
        "hyaluronic-acid", "히알루론산",
        ("히알루론산", "하이알루로닉애씨드", "소듐하이알루로네이트", "히알루론산나트륨",
         "hyaluronic acid", "sodium hyaluronate"),
        (C.DRY,),
        "물을 붙잡아 피부 수분을 늘린다. 0.1% 크림을 60일 쓴 시험에서 수분과 탄력이 좋아졌다.",
        "분자 크기에 따라 작용이 다르다. 건조한 곳에서는 크림을 덧바르는 편이 좋다.",
        E.STRONG, (pubmed(22052267), pmc(10078143), MOISTURIZERS),
    ),
    Ingredient(
        "squalane", "스쿠알란", ("스쿠알란", "squalane"),
        (C.DRY,),
        "피부 기름 성분인 스쿠알렌을 안정하게 만든 오일로, 피부를 부드럽게 한다.",
        "근거 자료는 대부분 스쿠알렌을 다룬 실험실·동물 연구다.",
        E.WEAK, (pmc(6253993),),
    ),
    Ingredient(
        "urea", "우레아(요소)", ("우레아", "urea"),
        (C.DRY, C.BARRIER, C.TEXTURE),
        "10% 이하에서는 수분을 지키고, 그보다 진하면 굳은 각질을 무르게 한다.",
        "진할수록 따가울 수 있다. 상처나 예민한 부위에는 조심한다.",
        E.STRONG, (pubmed(30378232), pmc(8611129)), caution_for=(C.SENSITIVE,),
    ),
    Ingredient(
        "petrolatum", "바셀린(페트롤라툼)", ("바셀린", "페트롤라툼", "페트롤레이텀", "petrolatum"),
        (C.DRY, C.BARRIER),
        "피부 위에 막을 만들어 수분이 날아가지 않게 막는다. 막는 힘이 가장 강한 편이다.",
        "번들거리고 무겁게 느껴질 수 있다.",
        E.STRONG, (MOISTURIZERS,),
    ),
    # 장벽·진정
    Ingredient(
        "ceramide", "세라마이드",
        ("세라마이드", "ceramide", "하이드록시프로필비스팔미타마이드엠이에이"),
        (C.DRY, C.BARRIER, C.SENSITIVE),
        "피부 장벽을 이루는 기름 성분이다. 아토피 피부 연구에서 증상 점수를 다른 보습제보다 조금 더 낮췄다.",
        "수분 손실을 막는 효과는 다른 보습제와 뚜렷한 차이가 없었다.",
        E.SOME, (pmc(10162745), pmc(8459234)),
    ),
    Ingredient(
        "panthenol", "판테놀", ("판테놀", "덱스판테놀", "프로비타민B5", "panthenol", "dexpanthenol"),
        (C.DRY, C.BARRIER, C.SENSITIVE),
        "수분을 붙잡고 피부 장벽 회복을 돕는다. 자극받은 피부의 건조함과 거칠어짐을 줄인 연구가 있다.",
        "대체로 순하며 자극이나 알레르기는 드물다.",
        E.STRONG, (pubmed(12113650), pmc(9322723)),
    ),
    Ingredient(
        "centella", "병풀(시카)",
        ("병풀", "시카", "센텔라", "마데카소사이드", "아시아티코사이드", "마데카식애씨드", "아시아틱애씨드",
         "centella", "cica", "madecassoside", "asiaticoside"),
        (C.SENSITIVE, C.BARRIER),
        "진정 화장품에 널리 쓰인다. 상처 회복을 도운 작은 임상 시험이 있다.",
        "여드름이나 민감 피부에 관한 근거는 주로 실험실·동물 연구다.",
        E.SOME, (pmc(8627341),),
    ),
    Ingredient(
        "allantoin", "알란토인", ("알란토인", "allantoin"),
        (C.SENSITIVE,),
        "피부를 부드럽게 하는 성분으로, 진정 제품에 자주 들어간다. 2%까지의 사용은 안전하다고 평가됐다.",
        "안전성 자료는 있지만 진정 효과를 확인한 자료는 적다.",
        E.WEAK, (pubmed(20448269),),
    ),
    Ingredient(
        "oat", "귀리(오트)", ("귀리", "오트", "콜로이달오트밀", "avena sativa", "colloidal oatmeal"),
        (C.DRY, C.BARRIER, C.SENSITIVE),
        "귀리 로션을 쓴 작은 시험들에서 건조함, 거칠어짐, 가려움이 줄었다.",
        "귀리 알레르기가 있으면 피한다.",
        E.SOME, (pubmed(27272074), pubmed(25607907)),
    ),
    Ingredient(
        "beta-glucan", "베타글루칸", ("베타글루칸", "beta-glucan", "β-glucan"),
        (C.DRY, C.SENSITIVE),
        "귀리나 버섯에서 얻으며, 피부에 수분막을 만들어 보습과 진정을 돕는 것으로 알려졌다.",
        "사람을 대상으로 한 연구는 작고 적다.",
        E.WEAK, (pmc(12023766),),
    ),
    Ingredient(
        "heartleaf", "어성초(약모밀)", ("어성초", "약모밀", "houttuynia"),
        (C.SENSITIVE,),
        "실험실 연구에서 염증과 산화를 줄이는 작용이 보고돼 진정 제품에 쓰인다.",
        "피부에 발랐을 때의 효과를 확인한 연구는 거의 없다.",
        E.WEAK, (pmc(9501394),),
    ),
    Ingredient(
        "mugwort", "쑥", ("쑥", "쑥추출물", "artemisia"),
        (C.BARRIER,),
        "사람 피부 세포 실험에서 장벽 단백질을 늘렸다.",
        "세포 실험 결과라 실제 피부에서도 같은지는 확인되지 않았다.",
        E.WEAK, (pmc(5618597),),
    ),
    Ingredient(
        "propolis", "프로폴리스", ("프로폴리스", "propolis"),
        (),
        "벌집에서 얻는 성분으로 영양·진정을 내세운 제품에 쓰이지만, 효과를 확인할 자료는 찾지 못했다.",
        "알레르기 접촉피부염을 일으킬 수 있다.",
        E.WEAK, ("https://dermnetnz.org/topics/contact-allergy-to-propolis", pmc(8809652)),
        caution_for=(C.SENSITIVE,),
    ),
    Ingredient(
        "snail", "달팽이 점액", ("달팽이점액", "달팽이분비물", "스네일", "snail"),
        (C.DRY,),
        "보습 제품에 쓰이는 점액 성분이다.",
        "품질 기준과 사람 대상 연구가 더 필요하다.",
        E.WEAK, (pmc(11840295),),
    ),
    # 잡티
    Ingredient(
        "niacinamide", "나이아신아마이드",
        ("나이아신아마이드", "니아신아마이드", "비타민B3", "niacinamide", "nicotinamide"),
        (C.SPOT, C.OIL, C.BARRIER, C.ACNE),
        "비타민 B3의 한 종류다. 식약처 고시에 미백 성분으로 올라 있고, 피지와 장벽에 관한 연구도 있다.",
        "대체로 순하다고 보고됐다. 처음 쓰는 제품은 조금씩 시작한다.",
        E.STRONG, (MFDS, pmc(11047333), pubmed(34844552)), notified_amount="2~5%",
    ),
    Ingredient(
        "vitamin-c", "비타민 C",
        ("비타민C", "아스코빅애씨드", "아스코르브산", "에칠아스코빌에텔", "에틸아스코빌에터",
         "에틸아스코르브산", "아스코빌글루코사이드", "마그네슘아스코빌포스페이트",
         "아스코빌테트라이소팔미테이트", "ascorbic acid", "ascorbyl glucoside"),
        (C.SPOT, C.WRINKLE),
        "산화를 막고 색소가 생기는 것을 줄인다. 콜라겐이 만들어지는 과정에도 관여한다.",
        "쉽게 변질된다. 순수 비타민 C는 산성이 강한 제품이 많아, 예민하면 조금씩 시작한다.",
        E.SOME, (MFDS, pmc(5605218), pubmed(34559950)), caution_for=(C.SENSITIVE,),
        notified_amount="유도체만 해당: 에칠아스코빌에텔 1~2%, 아스코빌글루코사이드 2%, "
        "마그네슘아스코빌포스페이트 3%, 아스코빌테트라이소팔미테이트 2%",
    ),
    Ingredient(
        "arbutin", "알부틴", ("알부틴", "알파알부틴", "arbutin", "alpha-arbutin"),
        (C.SPOT,),
        "색소를 만드는 효소의 작용을 줄인다. 식약처 고시에 미백 성분으로 올라 있다.",
        "유럽 전문가 위원회는 얼굴 크림에서 알파알부틴 2%, 베타알부틴 7%까지 안전하다고 보았다.",
        E.STRONG,
        (MFDS, "https://health.ec.europa.eu/publications/"
               "safety-alpha-arbutin-and-beta-arbutin-cosmetic-products_en"),
        notified_amount="2~5%",
    ),
    Ingredient(
        "tranexamic-acid", "트라넥삼산", ("트라넥삼산", "트라넥사믹애씨드", "tranexamic acid"),
        (C.SPOT,),
        "기미와 잡티 연구에서 색소를 줄인 결과가 있다.",
        "연구에는 먹는 약과 주사도 섞여 있어, 화장품에서도 같은 정도라고 볼 수는 없다.",
        E.SOME, (pmc(12848551),),
    ),
    # 주름
    Ingredient(
        "retinol", "레티놀",
        ("레티놀", "레티날", "레티닐팔미테이트", "레티날데하이드", "retinol", "retinal", "retinyl palmitate"),
        (C.WRINKLE, C.SPOT, C.TEXTURE),
        "비타민 A의 한 종류다. 잔주름과 색소를 줄인 연구가 있고, 식약처 고시에 주름개선 성분으로 올라 있다.",
        "따갑고 각질이 일어날 수 있다. 밤에 조금씩 시작하고 낮에는 자외선 차단제를 바른다. "
        "임신 중이거나 계획이 있으면 피하고 의사와 상의한다.",
        E.STRONG, (MFDS, pmc(12289910), pmc(9618501), pmc(11788006)),
        caution_for=(C.SENSITIVE, C.DRY), avoid_in_pregnancy=True,
        notified_amount="레티놀 2,500IU/g, 레티닐팔미테이트 10,000IU/g",
    ),
    Ingredient(
        "adenosine", "아데노신", ("아데노신", "adenosine"),
        (C.WRINKLE,),
        "식약처 고시에 주름개선 성분으로 올라 있다. 두 달 쓴 시험에서 눈가 피부가 매끄러워졌다.",
        "상품에 든 함량은 시험이나 고시의 함량과 다를 수 있다.",
        E.STRONG, (MFDS, pubmed(18489289)), notified_amount="0.04%",
    ),
    Ingredient(
        "peptide", "펩타이드", ("펩타이드", "펩티드", "peptide"),
        (C.WRINKLE,),
        "아미노산이 이어진 성분이다. 그중 팔미토일펜타펩타이드는 93명이 12주 쓴 시험에서 잔주름을 줄였다.",
        "종류가 아주 많아서, 한 종류의 결과를 다른 펩타이드에 그대로 적용할 수 없다.",
        E.SOME, (pubmed(18492182),),
    ),
    Ingredient(
        "bakuchiol", "바쿠치올", ("바쿠치올", "bakuchiol"),
        (C.WRINKLE, C.SPOT),
        "44명이 12주 쓴 시험에서 레티놀과 비슷하게 주름과 색소를 줄이고, 따가움은 더 적었다.",
        "큰 연구가 부족해 레티놀을 완전히 대신한다고 보기는 어렵다.",
        E.SOME, (pubmed(29947134),),
    ),
    # 각질·피지
    Ingredient(
        "aha", "AHA(글라이콜릭·락틱애씨드)",
        ("AHA", "글라이콜릭애씨드", "글리콜산", "락틱애씨드", "젖산", "만델릭애씨드",
         "glycolic acid", "lactic acid", "mandelic acid"),
        (C.TEXTURE, C.WRINKLE),
        "피부 표면의 묵은 각질이 떨어지게 도와 결을 매끄럽게 한다.",
        "쓰는 동안과 그 뒤 일주일까지 햇볕에 더 쉽게 탈 수 있어 자외선 차단제가 꼭 필요하다. 따가울 수 있다.",
        E.SOME, ("https://www.fda.gov/cosmetics/cosmetic-ingredients/alpha-hydroxy-acids", pmc(3047947)),
        caution_for=(C.SENSITIVE,),
    ),
    # 'BHA'는 aliases에 넣지 않습니다. 산화방지제 부틸하이드록시아니솔도 BHA라고 적기 때문입니다.
    Ingredient(
        "salicylic-acid", "살리실산(BHA)",
        ("살리실릭애씨드", "살리실산", "salicylic acid"),
        (C.ACNE, C.OIL, C.TEXTURE),
        "각질과 피지를 없애 여드름성 피부 완화를 돕는다. 식약처 고시는 씻어내는 세정 제품만 해당한다.",
        "자외선 차단제를 함께 쓴다. 영유아에게는 쓰지 않는다. 국내 일반 화장품에서는 보존제로만 쓸 수 있다.",
        E.STRONG,
        (MFDS, "https://www.mfds.go.kr/brd/m_768/view.do?seq=3659",
         "https://www.fda.gov/cosmetics/cosmetic-ingredients/beta-hydroxy-acids"),
        caution_for=(C.SENSITIVE, C.DRY), notified_amount="0.5% (씻어내는 제품)", rinse_off_only=True,
    ),
    Ingredient(
        "pha", "PHA(글루코노락톤)",
        ("PHA", "글루코노락톤", "락토바이오닉애씨드", "gluconolactone", "lactobionic acid"),
        (C.TEXTURE, C.WRINKLE),
        "AHA와 비슷하게 각질을 정돈한다. 12주 비교 시험에서 AHA보다 따가움이 적었다.",
        "순한 편이지만 산 성분이므로 예민할 때는 쉬어 간다.",
        E.SOME, (pubmed(15002657), pmc(3047947)),
    ),
    Ingredient(
        "azelaic-acid", "아젤라익애씨드", ("아젤라익애씨드", "아젤라산", "azelaic acid"),
        (C.ACNE, C.SPOT),
        "여드름과 기미 연구에서 효과가 확인됐다.",
        "연구는 대부분 15~20%의 약으로 했으므로 화장품에서는 약할 수 있다. 예민한 피부는 따가울 수 있다.",
        E.SOME, (pubmed(37550898), "https://dermnetnz.org/topics/azelaic-acid"),
        caution_for=(C.SENSITIVE,),
    ),
    Ingredient(
        "tea-tree", "티트리", ("티트리", "tea tree", "melaleuca"),
        (C.ACNE,),
        "티트리 오일을 쓴 7개 연구(445명)를 모아 보니 여드름이 조금 줄었다.",
        "오래돼 산화된 오일은 알레르기를 일으키기 쉽다. 원액을 그대로 바르지 않는다.",
        E.SOME, (pubmed(42098589), pubmed(27173437)), caution_for=(C.SENSITIVE,),
    ),
    Ingredient(
        "green-tea", "녹차", ("녹차", "그린티", "카멜리아시넨시스", "camellia sinensis", "EGCG"),
        (C.OIL, C.ACNE),
        "바르는 녹차 성분이 피지와 여드름을 줄일 수 있다는 작은 연구들이 있다.",
        "연구 수가 적어 큰 효과를 기대하기는 어렵다.",
        E.WEAK, (pmc(5384166),),
    ),
    # 자외선 차단
    Ingredient(
        "mineral-filter", "무기 자외선 차단 성분",
        ("징크옥사이드", "티타늄디옥사이드", "산화아연", "이산화티탄", "무기자차",
         "zinc oxide", "titanium dioxide"),
        (C.SUN, C.SENSITIVE),
        "징크옥사이드와 티타늄디옥사이드다. 자극이 적은 편이라 예민한 피부에 권하는 경우가 많다.",
        "하얗게 뜨거나 뻑뻑할 수 있다. 자외선 차단이 아니라 색을 내려고 넣은 제품도 있다.",
        E.STRONG,
        (MFDS, "https://www.aad.org/public/everyday-care/sun-protection/"
               "shade-clothing-sunscreen/sunscreen-faqs",
         "https://dermnetnz.org/topics/topical-sunscreen-agents"),
        notified_amount="각각 최대 25%",
    ),
    Ingredient(
        "organic-filter", "유기 자외선 차단 성분",
        ("에칠헥실메톡시신나메이트", "에틸헥실메톡시신나메이트", "옥토크릴렌", "부틸메톡시디벤조일메탄",
         "아보벤존", "에칠헥실살리실레이트", "에틸헥실살리실레이트", "호모살레이트", "에칠헥실트리아존",
         "에틸헥실트리아존", "비스-에칠헥실옥시페놀메톡시페닐트리아진",
         "비스-에틸헥실옥시페놀메톡시페닐트리아진", "디에칠아미노하이드록시벤조일헥실벤조에이트",
         "디에틸아미노하이드록시벤조일헥실벤조에이트", "유기자차", "octocrylene", "avobenzone"),
        (C.SUN,),
        "자외선을 흡수한다. 하얗게 뜨는 현상이 적고 발림이 가벼운 편이다.",
        "드물게 알레르기나 햇빛 알레르기 반응이 생길 수 있다.",
        E.STRONG, (MFDS, "https://dermnetnz.org/topics/topical-sunscreen-agents"),
        caution_for=(C.SENSITIVE,), notified_amount="성분마다 최대 함량이 다름",
    ),
    # 주의 성분
    Ingredient(
        "fragrance", "향료",
        ("향료", "리모넨", "리날룰", "시트랄", "제라니올", "시트로넬올", "라벤더오일",
         "fragrance", "parfum", "limonene", "linalool"),
        (),
        "좋은 향을 내려고 넣는다. 피부에 도움을 주는 성분은 아니다.",
        "성인의 최대 4.5%가 향료 알레르기를 가진 것으로 추정된다. 예민하면 향이 없는 제품이 낫다. "
        "국내에서는 알레르기를 일으킬 수 있는 25가지를 따로 표시한다.",
        E.STRONG, (pubmed(31433384), "https://www.mfds.go.kr/eng/brd/m_75/view.do?seq=13"),
        caution_for=(C.SENSITIVE,),
    ),
    Ingredient(
        "ethanol", "에탄올(변성알코올)",
        ("에탄올", "변성알코올", "알코올", "alcohol denat", "ethanol"),
        (),
        "빨리 마르고 산뜻한 느낌을 준다. 피부에 도움을 주는 성분은 아니다.",
        "진하면 장벽을 약하게 하고 건조하게 할 수 있다. 다만 12% 크림을 쓴 작은 시험에서는 큰 문제가 없었다.",
        E.SOME, (pmc(12436639), pubmed(17578437)), caution_for=(C.SENSITIVE, C.DRY),
    ),
    Ingredient(
        "sls", "소듐라우릴설페이트(SLS)",
        ("소듐라우릴설페이트", "소듐라우릴황산염", "SLS", "sodium lauryl sulfate"),
        (),
        "거품이 풍부하고 세정력이 강하다. 씻어내는 제품에 쓰인다.",
        "피부 장벽을 자극해 건조하게 할 수 있다. 예민하면 약산성의 순한 세정제가 낫다.",
        E.STRONG, (pubmed(14728695), pmc(8954092)), caution_for=(C.SENSITIVE, C.DRY, C.BARRIER),
    ),
]


def _pattern(aliases: tuple[str, ...]) -> re.Pattern:
    """'비타민 C'와 '비타민C'를 같게 보고, 다른 낱말의 일부이거나 '무첨가'이면 찾지 않습니다.

    앞에 글자가 붙으면 다른 성분으로 봅니다: '페녹시에탄올'은 에탄올이 아니고, '무향료'는 향료가 없다는 뜻입니다.
    영어는 뒤에 글자가 붙어도 다른 낱말입니다: 'retinal'과 'retinally'.
    """
    names = []
    for alias in sorted(aliases, key=len, reverse=True):
        name = r"\s*".join(re.escape(letter) for letter in alias.replace(" ", ""))
        names.append(name + (r"(?![a-z])" if alias.isascii() else ""))
    return re.compile(
        rf"(?<![^\W\d_])(?:{'|'.join(names)})(?![\s-]*(?:무첨가|미첨가|프리|free|없))", re.IGNORECASE
    )


PATTERNS = [(ingredient, _pattern(ingredient.aliases)) for ingredient in INGREDIENTS]


def find_ingredients(text: str) -> list[Ingredient]:
    """상품의 성분 글에서, 문서가 있는 성분을 찾습니다."""
    return [ingredient for ingredient, pattern in PATTERNS if pattern.search(text)]
