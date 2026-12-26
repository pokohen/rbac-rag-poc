# rbac-rag-poc

JWT 로그인과 권한 등급별 RAG 문서 조회를 보여주는 **교육용** 예제입니다. 두 가지 질문에 답합니다.

1. JWT를 왜 쓸까?
2. 권한이 없을 때 왜 404를 줄까?

> 문서 내용은 전부 지어낸 가짜입니다. 실제 서비스에 그대로 쓰지 마세요.

## 실행 방법

Python 3.12~3.14가 필요합니다(검색 모델 라이브러리가 아직 3.15를 지원하지 않습니다). 질문하려면 각자 자기 Claude API 키가 필요합니다. 키 없이도 로그인, 문서 조회, 404 비교, 테스트는 됩니다. 처음 켤 때 검색 모델 약 800MB를 `.models`에 내려받습니다.

```bash
python3.13 -m venv .venv   # 3.12나 3.14도 됩니다
source .venv/bin/activate
pip install -r requirements.txt

# JWT 비밀키를 만들어 .env에 저장 (.env는 커밋되지 않습니다)
echo "JWT_SECRET=$(python -c 'import secrets; print(secrets.token_hex(32))')" > .env

uvicorn app.main:app --env-file .env
```

### 내 Claude API 키 등록하기

로그인한 뒤 각자 자기 Claude API 키를 등록해야 질문할 수 있습니다. 찾은 근거를 Claude가 읽고 답변을 씁니다. 요금은 **질문한 사람의 키**로만 나갑니다. 서버 주인의 키를 함께 쓰는 기능은 일부러 넣지 않았습니다.

응답의 `answered_by`가 `llm`이면 Claude가 쓴 답이고, `sources`면 근거를 그대로 이어 붙인 답, `none`이면 답을 찾지 못한 것입니다. 키를 등록하지 않고 질문하면 403과 함께 키가 필요하다고 알려줍니다. 등록한 키로 호출이 실패하면 `sources` 방식이 되고, 질문 다시 쓰기는 건너뜁니다.

- 키는 [Claude Console](https://platform.claude.com/settings/keys)에서 만듭니다. claude.ai 구독과는 별개이고, 쓴 만큼 요금이 나옵니다. 지출 한도를 걸어 둔 전용 키를 권합니다.
- 키는 암호화해 `app.db`에 저장하고, 등록한 뒤에는 끝 네 글자만 보여줍니다. 다만 서버를 관리하는 사람은 `.env`의 `JWT_SECRET`으로 풀 수 있으니, **믿을 수 있는 서버에만 등록하세요.**
- `JWT_SECRET`을 바꾸면 저장된 키를 풀 수 없어 다시 등록해야 합니다.
- 질문과 찾은 근거, 그리고 질문을 다시 쓸 때는 최근 대화 5개가 Anthropic API로 전송됩니다. 테스트는 실제 API를 부르지 않습니다.
- 다른 컴퓨터에서 접속하게 하려면 반드시 HTTPS를 쓰세요. HTTP로는 비밀번호와 키가 그대로 노출됩니다.

### 둘러보기

브라우저에서 http://127.0.0.1:8000 을 열면 사용자 화면이 나옵니다. 등급을 바꿔 가며 같은 질문을 하고, 왼쪽 문서 목록이 어떻게 달라지는지 보세요. 권한 없는 문서의 404는 아래 [curl 예시](#curl로-따라-하기)로 확인합니다. API를 직접 눌러 보려면 http://127.0.0.1:8000/docs 를 여세요. 테스트는 `python -m pytest`로 실행합니다. 진짜 검색 모델까지 확인하려면 `python -m pytest -m models`도 실행하세요.

### 계정 만들기

화면에서 **회원가입**하면 계정이 SQLite 파일 `app.db`에 저장됩니다(커밋되지 않습니다). 비밀번호는 원문이 아니라 argon2 해시로 저장됩니다.

가입하면 항상 1 일반 등급입니다. 등급은 서버를 다루는 사람이 터미널에서 바꾸거나, 관리자가 화면의 **비밀 방**에서 바꿉니다. 화면을 새로고침하면 적용됩니다.

```bash
python -m app.manage list
python -m app.manage set-level <아이디> exec   # staff(1 일반), lead(2 팀장), exec(3 임원)
```

### 관리자와 비밀 방

```bash
python -m app.manage add-admin <아이디>      # 해제는 remove-admin
```

`.env`에 `MASTER_PASSWORD=...`를 적고 서버를 켜면 관리자 계정 `master`가 만들어집니다. 값을 바꾸고 다시 켜면 비밀번호도 바뀝니다. 추측하기 어려운 값을 쓰세요.

관리자로 로그인하면 왼쪽에 **비밀 방**이 보이고, 회원들의 등급을 바꿀 수 있습니다. 관리자가 아닌 사람이 이 주소를 부르면 없는 주소와 똑같은 404를 받습니다.

- 아이디가 `master`인지로 판단하지 않고 DB의 관리자 표시를 봅니다. 이름으로 판단하면 그 이름으로 먼저 가입한 사람이 관리자가 됩니다.
- 등급과 달리 관리자 여부는 토큰에 담지 않고 매번 DB에서 확인합니다. 조회가 한 번 늘지만, 해제하면 바로 막힙니다.
- 화면 코드는 누구나 볼 수 있으므로 비밀 방이라는 기능이 있다는 사실까지 숨기지는 못합니다. 지켜지는 것은 회원 목록과 등급 변경입니다.
- 관리자 계정에는 반드시 어려운 비밀번호를 쓰세요. 뚫리면 모든 등급이 뚫립니다.

### (선택) 데모 계정

아래 curl 예시를 따라 하려면 데모 계정을 넣으세요. **비밀번호가 여기 공개되어 있으니 실제 서비스에서는 절대 만들지 마세요.**

```bash
python -m app.manage seed-demo
```

| 아이디 | 비밀번호 | 등급 |
|---|---|---|
| `staff` | `demo-staff-pw` | 1 일반 |
| `lead` | `demo-lead-pw` | 2 팀장 |
| `exec` | `demo-exec-pw` | 3 임원 |

## curl로 따라 하기

데모 계정을 넣고(`python -m app.manage seed-demo`), 서버를 켜 둔 채 다른 터미널에서 실행하세요.

```bash
# 1. 로그인해서 토큰 받기
TOKEN=$(curl -s localhost:8000/login -H 'Content-Type: application/json' \
  -d '{"username":"staff","password":"demo-staff-pw"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')

# 2. 내 Claude 키를 등록하고 질문하기 (등록 전에는 403)
read -rs CLAUDE_KEY   # 키를 붙여 넣고 Enter (화면에 보이지 않습니다)
curl -s -X PUT localhost:8000/api-key -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d "{\"api_key\":\"$CLAUDE_KEY\"}"
curl -s localhost:8000/query -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"question":"성과급 지급 기준이 뭐야?"}'

# 3. 볼 수 있는 청크: 200
curl -i localhost:8000/chunks/bonus-payday -H "Authorization: Bearer $TOKEN"

# 4. 임원 전용 문서와 아예 없는 문서: 둘 다 똑같은 404
curl -i localhost:8000/documents/reorg-plan -H "Authorization: Bearer $TOKEN"
curl -i localhost:8000/documents/no-such-id -H "Authorization: Bearer $TOKEN"

# 5. 토큰 없이: 401
curl -i localhost:8000/documents/reorg-plan
```

1번을 `lead`나 `exec` 계정으로 바꿔 다시 해 보세요. 키는 계정마다 따로 등록해야 합니다. 같은 질문인데 팀장용, 임원용 근거가 더해지고, `exec`는 `reorg-plan`도 볼 수 있습니다.

## JWT를 왜 쓸까?

HTTP 서버는 요청이 올 때마다 "누가 보냈는지"를 새로 확인해야 합니다. 매번 비밀번호를 보내는 것은 위험하고, `level=3` 같은 값을 그냥 받으면 누구나 임원이라고 거짓말할 수 있습니다.

JWT는 서버가 **서명한 출입증**입니다.

```
헤더.payload.서명
     └ {"sub": "staff", "level": 1, "iat": ..., "exp": ...}
```

- **위조를 알아챌 수 있습니다.** `level`을 3으로 고치면 서명이 맞지 않습니다. 서명은 비밀키를 가진 서버만 만들 수 있습니다.
- **세션을 저장하지 않아도 됩니다.** 서명만 확인하면 되므로 요청마다 세션 저장소를 조회할 필요가 없습니다.

이 예제는 등급을 검증된 토큰에서만 읽습니다([app/auth.py](app/auth.py)). 서명 알고리즘은 HS256으로 고정했습니다. 토큰이 스스로 적어 온 `alg`를 믿으면 "서명 없음(`alg=none`)"이라고 적은 가짜 토큰이 통과할 수 있습니다.

### JWT의 한계

- **payload는 누구나 읽을 수 있습니다.** 암호화가 아니라 base64url 인코딩일 뿐입니다. 비밀번호나 개인정보를 넣지 마세요. 서명은 내용을 숨기지 않고, 바뀌지 않았음만 보장합니다.
- **만료 전에 폐기하기 어렵습니다.** 서버가 토큰 목록을 갖고 있지 않으므로, 토큰을 도둑맞거나 임원이 일반으로 바뀌어도 기존 토큰은 만료될 때까지 통합니다. 그래서 만료를 15분으로 짧게 잡았습니다. 이 단점을 줄이려고 아래의 refresh 토큰을 함께 씁니다.
- **훔친 토큰도 진짜로 통합니다.** 실제 서비스에서는 반드시 HTTPS로 주고받아야 합니다.

### access 토큰과 refresh 토큰

15분마다 다시 로그인하면 불편하고, 그렇다고 JWT를 7일짜리로 만들면 도둑맞았을 때 위험합니다. 그래서 토큰을 둘로 나눕니다([app/sessions.py](app/sessions.py)).

| | access 토큰 | refresh 토큰 |
|---|---|---|
| 하는 일 | API를 부를 때마다 보여주는 출입증 | 새 출입증을 받을 때만 쓰는 교환권 |
| 모양 | JWT (아이디와 등급이 들어 있음) | 의미 없는 긴 난수 |
| 유효 시간 | 15분 | 7일 |
| 브라우저에서 | 자바스크립트 변수 (새로고침하면 사라짐) | HttpOnly 쿠키 (자바스크립트가 못 읽음) |
| 서버에서 | 저장하지 않고 서명만 확인 | DB에 해시를 저장하고 매번 확인 |
| 취소 | 어려움. 만료를 기다림 | 바로 됨. 로그아웃하면 DB에서 지움 |

- 새로고침하거나 access 토큰이 만료되면, 화면이 `POST /auth/refresh`로 새 access 토큰을 받습니다.
- 이때 등급을 DB에서 다시 읽으므로 바뀐 등급도 적용됩니다.
- 로그아웃해도 이미 발급한 access 토큰은 길어야 15분 동안 남습니다.
- refresh 토큰을 쓸 때마다 새것으로 바꾸면(rotation) 도난을 알아챌 수 있지만, 여러 탭에서 동시에 쓰는 경우까지 다뤄야 해서 뺐습니다.

## 401, 403, 404

| 코드 | 뜻 | 이 예제에서 |
|---|---|---|
| 401 | 누구인지 확인되지 않음 | 로그인 실패, 토큰 없음·위조·만료 |
| 403 | 누구인지는 알지만 허용되지 않음 | Claude 키를 등록하지 않고 질문함 |
| 404 | 그런 것은 없음 | 없는 문서, **그리고 권한 없는 문서** |

### 왜 403이 아니라 404일까?

일반 직원이 `reorg-plan`(조직 개편 계획)을 조회했다고 해 봅시다.

- **403**이면 내용은 못 봐도 "조직 개편 계획이 **있구나**"를 알게 됩니다. ID를 바꿔 가며 찔러 보면 비밀 문서 목록도 만들 수 있습니다.
- **404**이면 문서가 없는 것인지 권한이 없는 것인지 구분할 수 없습니다.

상태코드만 같고 본문이 "권한이 없습니다"라면 소용이 없으므로 **본문까지 똑같아야** 합니다. 테스트에서도 본문을 바이트 단위로 비교합니다.

대신 단점도 있습니다. 정당한 사용자가 권한을 신청해야 하는 상황인지 알기 어렵고, 원인을 찾기도 힘듭니다. 존재 자체가 비밀이 아니라면 403으로 이유를 알려주는 편이 친절합니다. 이 예제에서도 Claude 키 없이 질문하면 403을 줍니다. 숨길 것이 없고, 키를 등록하면 된다는 것을 알아야 하기 때문입니다.

## RAG에서 권한 지키기: 먼저 거르고, 그다음 찾기

문서 조각(청크)마다 필요 등급이 있고, `필요 등급 <= 내 등급`인 청크만 검색 후보가 됩니다([app/search.py](app/search.py)).

```
질문 → [토큰의 등급으로 후보 거르기] → [후보 안에서 검색] → [답변 만들기]
```

- **LLM에게 "숨겨 줘"라고 지시하면?** LLM은 이미 내용을 읽었으므로 교묘한 질문에 말해 버릴 수 있습니다. 애초에 주지 않은 내용은 말할 수 없습니다.
- **검색한 뒤에 거르면?** 상위 3개가 전부 임원 문서일 때 모두 지워져, 볼 수 있는 문서가 있는데도 결과가 비게 됩니다. 결과가 줄어든 것이 숨은 문서가 있다는 단서도 됩니다.

LLM을 켜도 [app/llm.py](app/llm.py)에는 이미 걸러진 청크만 전달됩니다.

## 검색과 답변의 전체 흐름

```mermaid
flowchart TD
    Q[사용자 질문] --> F[등급으로 후보 거르기]
    F --> B[BM25 검색: 단어로 찾기] & V[벡터 검색: 의미로 찾기]
    B & V --> R[RRF: 두 순위 합치기]
    R --> C[크로스 인코더: 관련도 다시 채점]
    C --> T{기준 통과 문서 있음?}
    T -- 예 --> A[LLM 답변 생성: 문서 + 질문]
    T -- 아니오 --> L{재시도 가능? 최대 2번}
    L -- 예 --> W[LLM 질문 다시 쓰기: 대화 + 질문]
    W --> F
    L -- 아니오 --> N[답을 찾지 못했습니다]
```

- **왜 두 가지로 검색할까?** BM25는 정확한 단어에, 벡터 검색은 "합치는 거"와 "조직 개편"처럼 다른 말로 쓴 같은 뜻에 강합니다.
- **왜 다시 채점할까?** 앞의 두 검색은 "그나마 가까운 것"을 내놓습니다. 크로스 인코더는 질문과 문서를 함께 읽어 정말 관련 있는지 점수를 매기므로, "답이 없다"를 판단할 수 있습니다.
- **왜 코드로 통제할까?** 다시 시도할지, 몇 번까지 할지는 [app/harness.py](app/harness.py)가 정합니다. LLM에게 맡기면 끝없이 반복하거나 근거 없이 답할 수 있습니다.

권한이 없어서 못 찾은 경우에도 "답을 찾지 못했습니다"라고만 답합니다. 404와 같은 이유입니다. 화면에서는 이때 사내 문서만 답하도록 일부러 줄인 도우미라고 알리고 예시 질문을 보여주는데, 이 안내도 엉뚱한 질문일 때와 똑같습니다.

## 대화 기록

질문과 답변은 아이디별로 `app.db`에 저장되고, 다시 로그인하면 이어서 보입니다. 질문을 다시 쓸 때 최근 대화 5개를 참고하므로 "그건 언제야?" 같은 질문도 이해할 수 있습니다. 화면 오른쪽 위의 **대화 지우기**로 내 기록을 모두 지울 수 있습니다.

기록에도 권한이 필요합니다. 임원일 때 받은 답변에는 임원용 내용이 들어 있으므로, 답변 당시의 등급을 함께 저장하고 지금 등급 이하의 기록만 꺼냅니다([app/history.py](app/history.py)). 등급이 내려가면 예전 기록은 화면에도, LLM에게도 전달되지 않습니다.

## 코드 읽는 순서

| 파일 | 내용 |
|---|---|
| [app/users.py](app/users.py) | 등급, 계정, 비밀번호 확인 |
| [app/db.py](app/db.py) | SQLite 연결과 표 |
| [app/manage.py](app/manage.py) | 등급 변경, 데모 계정 (터미널 전용) |
| [app/auth.py](app/auth.py) | JWT 발급과 검증 |
| [app/sessions.py](app/sessions.py) | refresh 토큰으로 로그인 유지 |
| [app/documents.py](app/documents.py) | 가짜 문서 14개 (청크 52개) |
| [app/ingredients.py](app/ingredients.py) | 화장품 성분 문서 34개와 출처 (상품 찾기 기능 준비 중) |
| [app/products.py](app/products.py) | 상품 정보와 출처 저장 (products.db, 저장소에는 올리지 않음) |
| [app/collect.py](app/collect.py) | 웹 검색으로 상품 수집 (터미널 전용, 요금 한도 있음) |
| [app/search.py](app/search.py) | 권한 필터, BM25, 벡터 검색, RRF, 리랭크 |
| [app/models.py](app/models.py) | 내 컴퓨터에서 도는 검색 모델 2개 |
| [app/llm.py](app/llm.py) | Claude 호출: 답변 쓰기, 질문 다시 쓰기 |
| [app/keys.py](app/keys.py) | 사용자별 API 키 암호화 저장 |
| [app/harness.py](app/harness.py) | 전체 흐름, 기준 분기, 횟수 제한 |
| [app/history.py](app/history.py) | 아이디별 대화 기록 |
| [app/limits.py](app/limits.py) | 로그인과 회원가입 시도 횟수 제한 (IP마다 1분에 10번) |
| [app/main.py](app/main.py) | API와 화면 연결 |
| [app/index.html](app/index.html) | 사용자 화면 (회원가입, 로그인, 질문, 문서 열기) |
| [tests/test_app.py](tests/test_app.py) | 위 약속들을 확인하는 테스트 |
| [tests/test_ingredients.py](tests/test_ingredients.py) | 성분 문서의 출처와 이름 찾기 확인 |
| [tests/test_collect.py](tests/test_collect.py) | 지어낸 상품과 출처 거르기, 요금 한도 확인 |

이메일 확인, 비밀번호 재설정, 접근 기록은 단순하게 보이려고 뺐습니다. 실제 서비스라면 필요합니다.
