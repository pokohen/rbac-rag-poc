"""검색 대상 문서. 전부 지어낸 가상의 내용이며 실제 회사, 인물, 제품과 무관합니다.

등급은 문서가 아니라 '청크'마다 붙습니다. 그래서 한 문서 안에 등급이 섞일 수 있습니다.
ID에 순번(bonus-1, bonus-2...)을 쓰지 않은 이유: 번호가 비면 숨은 청크가 있다는 걸 눈치챌 수 있습니다.
문서 제목은 그 문서의 청크를 하나라도 볼 수 있는 사람에게 보입니다. 비밀을 제목에 쓰지 마세요.
"""

from dataclasses import dataclass

from app.users import Level


@dataclass(frozen=True)
class Chunk:
    id: str
    doc_id: str
    required_level: Level
    text: str


TITLES = {
    "bonus-guide": "성과급 안내",
    "vacation-guide": "휴가 안내",
    "work-guide": "근무 안내",
    "expense-guide": "비용과 출장 안내",
    "security-guide": "보안 안내",
    "onboarding-guide": "새 직원 안내",
    "welfare-guide": "복지 안내",
    "office-guide": "사무실 이용 안내",
    "review-guide": "인사 평가 안내",
    "hiring-guide": "채용 안내",
    "salary-guide": "급여 안내",
    "product-roadmap": "제품 계획",
    "finance-report": "경영 실적",
    "reorg-plan": "조직 개편 계획",
}

CHUNKS = [
    # 성과급 안내
    Chunk("bonus-payday", "bonus-guide", Level.STAFF,
          "성과급 지급 기준: 성과급은 매년 2월 급여일에 함께 지급한다."),
    Chunk("bonus-eligibility", "bonus-guide", Level.STAFF,
          "성과급 대상: 전년도에 6개월 이상 근무하고 지급일에 재직 중인 직원이 받는다. 휴직 기간은 근무 기간에서 뺀다."),
    Chunk("bonus-team-split", "bonus-guide", Level.LEAD,
          "성과급 지급 기준(팀장용): 팀장은 팀 성과급의 20%를 팀원 기여도에 따라 조정할 수 있다."),
    Chunk("bonus-appeal", "bonus-guide", Level.LEAD,
          "성과급 이의 처리(팀장용): 팀원이 결과에 이의를 내면 팀장은 7일 안에 면담하고 조정 사유를 기록한다."),
    Chunk("bonus-total-budget", "bonus-guide", Level.EXEC,
          "성과급 지급 기준(임원용): 올해 성과급 총예산은 가상화폐 단위로 7,777 별코인이다."),
    # 휴가 안내
    Chunk("vacation-request", "vacation-guide", Level.STAFF,
          "휴가 신청: 휴가는 사흘 전까지 사내 게시판에서 신청한다."),
    Chunk("vacation-days", "vacation-guide", Level.STAFF,
          "휴가 일수: 입사 첫해에는 매달 하루씩 생기고, 2년 차부터는 해마다 16일을 받는다."),
    Chunk("vacation-carryover", "vacation-guide", Level.STAFF,
          "남은 휴가: 쓰지 않은 휴가는 최대 5일까지 다음 해 3월 말까지 이월해 쓸 수 있다."),
    Chunk("vacation-sick", "vacation-guide", Level.STAFF,
          "병가: 아파서 쉴 때는 당일 오전 10시까지 팀 채팅방에 알린다. 사흘 이상 쉬면 진단서를 낸다."),
    Chunk("vacation-family", "vacation-guide", Level.STAFF,
          "경조 휴가: 본인 결혼은 5일, 직계 가족 장례는 5일, 배우자 출산은 10일을 쉰다."),
    Chunk("vacation-approval", "vacation-guide", Level.LEAD,
          "휴가 승인(팀장용): 팀장은 하루 안에 승인 여부를 정한다. 같은 날 팀원의 절반 넘게 쉬게 되면 날짜를 조율한다."),
    # 근무 안내
    Chunk("work-hours", "work-guide", Level.STAFF,
          "근무 시간: 하루 8시간 근무하며 오전 8시에서 10시 사이에 자유롭게 출근한다. 오전 11시부터 오후 4시까지는 모두 함께 일하는 시간이다."),
    Chunk("work-remote", "work-guide", Level.STAFF,
          "재택근무: 일주일에 이틀까지 집에서 일할 수 있다. 전날 오후 5시까지 팀 달력에 표시한다."),
    Chunk("work-overtime", "work-guide", Level.STAFF,
          "야근: 밤 9시 이후까지 일하면 저녁 식사와 택시를 쓸 수 있고, 다음 날 그만큼 늦게 출근할 수 있다."),
    Chunk("work-overtime-limit", "work-guide", Level.LEAD,
          "야근 관리(팀장용): 팀원의 추가 근무가 한 달 20시간을 넘으면 팀장은 업무를 나누고 인사팀에 알린다."),
    # 비용과 출장 안내
    Chunk("expense-claim", "expense-guide", Level.STAFF,
          "비용 청구: 업무에 쓴 돈은 영수증 사진과 함께 다음 달 5일까지 비용 시스템에 올린다."),
    Chunk("expense-meal", "expense-guide", Level.STAFF,
          "식대: 점심 식대는 하루 12 별코인까지 회사가 낸다. 남은 금액은 다음 날로 넘어가지 않는다."),
    Chunk("expense-trip", "expense-guide", Level.STAFF,
          "출장비: 숙박은 하룻밤 100 별코인, 식사는 하루 40 별코인까지 쓸 수 있다. 기차는 일반석이 원칙이다."),
    Chunk("expense-approval", "expense-guide", Level.LEAD,
          "비용 승인 한도(팀장용): 팀장은 한 건에 300 별코인까지 승인할 수 있다. 그보다 크면 재무팀 승인을 함께 받는다."),
    Chunk("expense-cut", "expense-guide", Level.EXEC,
          "비용 절감 계획(임원용): 하반기 출장 예산을 15% 줄이고, 줄인 돈은 신제품 개발에 쓴다."),
    # 보안 안내
    Chunk("security-password", "security-guide", Level.STAFF,
          "비밀번호 규칙: 12자 이상으로 만들고 다른 사이트와 같은 비밀번호를 쓰지 않는다. 2단계 인증을 반드시 켠다."),
    Chunk("security-lost", "security-guide", Level.STAFF,
          "분실 신고: 노트북이나 출입증을 잃어버리면 1시간 안에 보안팀에 알린다. 늦게 알려도 신고했다면 징계하지 않는다."),
    Chunk("security-phishing", "security-guide", Level.STAFF,
          "수상한 메일: 모르는 사람이 보낸 링크나 첨부 파일은 열지 말고 메일 화면의 신고 버튼을 누른다."),
    Chunk("security-access", "security-guide", Level.LEAD,
          "접근 권한 점검(팀장용): 팀장은 분기마다 팀원의 시스템 권한을 확인하고 필요 없는 권한을 없앤다."),
    Chunk("security-incident", "security-guide", Level.EXEC,
          "보안 사고 보고(임원용): 지난 분기에 시험용 서버 한 대가 외부에 열려 있던 일이 있었다. 고객 정보 피해는 없었고 재발 방지에 500 별코인을 배정했다."),
    # 새 직원 안내
    Chunk("onboarding-first-day", "onboarding-guide", Level.STAFF,
          "입사 첫날: 오전 10시에 1층 안내대에서 출입증과 노트북을 받고, 오후에는 회사 소개를 듣는다."),
    Chunk("onboarding-buddy", "onboarding-guide", Level.STAFF,
          "짝꿍 제도: 새 직원은 석 달 동안 다른 팀 선배 한 명과 짝이 되어 2주에 한 번 차를 마신다."),
    Chunk("onboarding-probation", "onboarding-guide", Level.LEAD,
          "수습 평가(팀장용): 팀장은 입사 후 석 달이 되기 2주 전까지 수습 평가서를 내고 정식 채용 의견을 적는다."),
    # 복지 안내
    Chunk("welfare-education", "welfare-guide", Level.STAFF,
          "교육비: 업무와 관련된 책과 강의에 1년에 200 별코인까지 지원한다. 강의는 끝까지 들어야 돌려받는다."),
    Chunk("welfare-health", "welfare-guide", Level.STAFF,
          "건강검진: 해마다 한 번 무료로 받을 수 있고, 검진받는 날은 반나절 유급으로 쉰다."),
    Chunk("welfare-club", "welfare-guide", Level.STAFF,
          "동호회: 다섯 명이 모이면 만들 수 있고 한 달에 30 별코인을 지원받는다."),
    Chunk("welfare-childcare", "welfare-guide", Level.STAFF,
          "육아 지원: 초등학교 입학 전 자녀가 있으면 하루 2시간까지 근무 시간을 줄일 수 있다."),
    # 사무실 이용 안내
    Chunk("office-meeting-room", "office-guide", Level.STAFF,
          "회의실 예약: 사내 달력에서 한 번에 2시간까지 예약한다. 10분이 지나도 오지 않으면 예약이 자동으로 취소된다."),
    Chunk("office-equipment", "office-guide", Level.STAFF,
          "장비 신청: 모니터나 키보드는 총무팀 게시판에 신청하면 사흘 안에 받는다. 노트북은 4년마다 바꿔 준다."),
    Chunk("office-visitor", "office-guide", Level.STAFF,
          "손님 방문: 하루 전까지 방문자 이름을 등록하고, 손님은 사무실 안에서 직원과 함께 다닌다."),
    # 인사 평가 안내
    Chunk("review-schedule", "review-guide", Level.LEAD,
          "인사 평가 일정: 팀장은 11월 말까지 팀원 평가를 제출한다."),
    Chunk("review-grades", "review-guide", Level.LEAD,
          "평가 등급: 별, 달, 구름 세 단계로 매기고, 별 등급은 팀원의 30%를 넘지 않는다."),
    Chunk("review-feedback", "review-guide", Level.LEAD,
          "평가 면담: 팀장은 12월 둘째 주까지 팀원과 30분 이상 일대일로 면담하고 내년 목표를 함께 정한다."),
    Chunk("review-promotion", "review-guide", Level.EXEC,
          "승진 심사(임원용): 내년에는 팀장 두 명을 새로 뽑는다. 후보는 별 등급을 2년 연속 받은 사람 중에서 정한다."),
    # 채용 안내
    Chunk("hiring-referral", "hiring-guide", Level.STAFF,
          "직원 추천: 추천한 사람이 입사해 석 달을 넘기면 추천한 직원에게 150 별코인을 준다."),
    Chunk("hiring-interview", "hiring-guide", Level.LEAD,
          "면접 진행(팀장용): 면접관은 두 명 이상이고, 면접이 끝나면 하루 안에 평가지를 쓴다. 결혼이나 출신 지역은 묻지 않는다."),
    Chunk("hiring-plan", "hiring-guide", Level.EXEC,
          "채용 계획(임원용): 내년에 개발 직군 12명, 영업 직군 3명을 뽑는다. 상반기에 3분의 2를 채운다."),
    # 급여 안내
    Chunk("salary-payday", "salary-guide", Level.STAFF,
          "급여일: 매달 25일에 월급을 준다. 25일이 쉬는 날이면 바로 앞 근무일에 준다."),
    Chunk("salary-raise-process", "salary-guide", Level.LEAD,
          "연봉 조정(팀장용): 팀장은 1월 셋째 주까지 팀원별 인상 의견을 낸다. 팀 평균 인상률은 4%를 넘길 수 없다."),
    Chunk("salary-raise-budget", "salary-guide", Level.EXEC,
          "연봉 인상 재원(임원용): 내년 연봉 인상에 모두 9,000 별코인을 쓰고, 핵심 인력을 붙잡는 데 1,200 별코인을 따로 둔다."),
    # 제품 계획
    Chunk("product-current", "product-roadmap", Level.STAFF,
          "제품 소개: 우리 회사는 가게 주인을 위한 예약 관리 앱 '별헤는예약'을 만든다. 이 앱은 가상의 제품이다."),
    Chunk("product-next-quarter", "product-roadmap", Level.LEAD,
          "다음 분기 제품 계획: 단골 손님에게 쿠폰을 보내는 기능을 먼저 만들고, 그다음 매출 통계 화면을 고친다."),
    Chunk("product-secret", "product-roadmap", Level.EXEC,
          "신제품 계획(임원용): 내년 가을에 음성으로 예약을 받는 새 서비스 '달토끼'를 내놓는다. 발표 전까지 팀장에게도 알리지 않는다."),
    # 경영 실적
    Chunk("finance-quarter", "finance-report", Level.EXEC,
          "분기 실적: 지난 분기 매출은 52,000 별코인, 이익은 4,300 별코인으로 매출은 앞 분기보다 8% 늘었다."),
    Chunk("finance-runway", "finance-report", Level.EXEC,
          "자금 현황: 지금 가진 돈으로 추가 투자 없이 20개월을 운영할 수 있다. 내년 여름에 투자 유치를 시작한다."),
    # 조직 개편 계획
    Chunk("reorg-plan", "reorg-plan", Level.EXEC,
          "조직 개편 계획: 내년 봄에 달빛팀과 구름팀을 하나로 합친다."),
    Chunk("reorg-leader", "reorg-plan", Level.EXEC,
          "조직 개편 후 운영: 합친 팀은 달빛팀 팀장이 맡고, 구름팀 팀장은 새로 생기는 고객경험팀으로 옮긴다. 인원은 줄이지 않는다."),
]
