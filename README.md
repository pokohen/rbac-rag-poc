# rbac-rag-poc

JWT 로그인과 권한 등급별 RAG 문서 조회를 보여주는 **교육용** 예제입니다. 두 가지 질문에 답합니다.

1. JWT를 왜 쓸까?
2. 권한이 없을 때 왜 404를 줄까?

> 문서 내용은 전부 지어낸 가짜입니다. 실제 서비스에 그대로 쓰지 마세요.

## 실행 방법

Python 3.10 이상이 필요합니다. LLM API 키는 없어도 됩니다.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# JWT 비밀키를 만들어 .env에 저장 (.env는 커밋되지 않습니다)
echo "JWT_SECRET=$(python -c 'import secrets; print(secrets.token_hex(32))')" > .env

uvicorn app.main:app --env-file .env
```

### (선택) Claude로 답변 만들기

`.env`에 `ANTHROPIC_API_KEY=...`를 추가하고 서버를 다시 시작하면, 찾은 근거를 Claude가 읽고 답변을 씁니다. 응답의 `answered_by`가 `llm`이면 Claude가 쓴 답이고, `sources`면 근거를 그대로 이어 붙인 답입니다. 키가 없거나 호출이 실패하면 자동으로 `sources` 방식이 됩니다.

키를 넣으면 질문과 찾은 근거가 Anthropic API로 전송되고 사용 요금이 나옵니다. 테스트는 키가 있어도 실제 API를 부르지 않습니다.

### 둘러보기

브라우저에서 http://127.0.0.1:8000 을 열면 사용자 화면이 나옵니다. 등급을 바꿔 가며 같은 질문을 하고 `reorg-plan` 문서를 열어 보세요. API를 직접 눌러 보려면 http://127.0.0.1:8000/docs 를 여세요. 테스트는 `python -m pytest`로 실행합니다.

### 계정 만들기

화면에서 **회원가입**하면 계정이 SQLite 파일 `app.db`에 저장됩니다(커밋되지 않습니다). 비밀번호는 원문이 아니라 argon2 해시로 저장됩니다.

가입하면 항상 1 일반 등급입니다. 등급은 서버를 관리하는 사람만 터미널에서 바꿀 수 있고, 다시 로그인하면 적용됩니다.

```bash
python -m app.manage list
python -m app.manage set-level <아이디> exec   # staff(1 일반), lead(2 팀장), exec(3 임원)
```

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

# 2. 질문하기: 일반 등급은 근거가 1개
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

1번을 `lead`나 `exec` 계정으로 바꿔 다시 해 보세요. 같은 질문인데 근거가 2개, 3개로 늘어나고, `exec`는 `reorg-plan`도 볼 수 있습니다.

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
- **만료 전에 폐기하기 어렵습니다.** 서버가 토큰 목록을 갖고 있지 않으므로, 토큰을 도둑맞거나 임원이 일반으로 바뀌어도 기존 토큰은 만료될 때까지 통합니다. 그래서 만료를 15분으로 짧게 잡았습니다. 즉시 막아야 한다면 폐기 목록이나 서버 세션이 필요합니다.
- **훔친 토큰도 진짜로 통합니다.** 실제 서비스에서는 반드시 HTTPS로 주고받아야 합니다.

## 401, 403, 404

| 코드 | 뜻 | 이 예제에서 |
|---|---|---|
| 401 | 누구인지 확인되지 않음 | 로그인 실패, 토큰 없음·위조·만료 |
| 403 | 누구인지는 알지만 허용되지 않음 | 쓰지 않음 |
| 404 | 그런 것은 없음 | 없는 문서, **그리고 권한 없는 문서** |

### 왜 403이 아니라 404일까?

일반 직원이 `reorg-plan`(조직 개편 계획)을 조회했다고 해 봅시다.

- **403**이면 내용은 못 봐도 "조직 개편 계획이 **있구나**"를 알게 됩니다. ID를 바꿔 가며 찔러 보면 비밀 문서 목록도 만들 수 있습니다.
- **404**이면 문서가 없는 것인지 권한이 없는 것인지 구분할 수 없습니다.

상태코드만 같고 본문이 "권한이 없습니다"라면 소용이 없으므로 **본문까지 똑같아야** 합니다. 테스트에서도 본문을 바이트 단위로 비교합니다.

대신 단점도 있습니다. 정당한 사용자가 권한을 신청해야 하는 상황인지 알기 어렵고, 원인을 찾기도 힘듭니다. 존재 자체가 비밀이 아니라면(예: 누구나 아는 관리자 메뉴) 403이 더 친절합니다.

## RAG에서 권한 지키기: 먼저 거르고, 그다음 찾기

문서 조각(청크)마다 필요 등급이 있고, `필요 등급 <= 내 등급`인 청크만 검색 후보가 됩니다([app/search.py](app/search.py)).

```
질문 → [토큰의 등급으로 후보 거르기] → [후보 안에서 검색] → [답변 만들기]
```

- **LLM에게 "숨겨 줘"라고 지시하면?** LLM은 이미 내용을 읽었으므로 교묘한 질문에 말해 버릴 수 있습니다. 애초에 주지 않은 내용은 말할 수 없습니다.
- **검색한 뒤에 거르면?** 상위 3개가 전부 임원 문서일 때 모두 지워져, 볼 수 있는 문서가 있는데도 결과가 비게 됩니다. 결과가 줄어든 것이 숨은 문서가 있다는 단서도 됩니다.

이해하기 쉽도록 검색은 두 글자씩 겹치는 정도를 세는 방식입니다. 실제로는 임베딩 검색으로 바꾸면 되지만, 거르는 순서는 그대로여야 합니다. LLM을 켜도 [app/answer.py](app/answer.py)에는 이미 걸러진 청크만 전달됩니다.

## 코드 읽는 순서

| 파일 | 내용 |
|---|---|
| [app/users.py](app/users.py) | 등급, 계정 저장(SQLite), 비밀번호 확인 |
| [app/manage.py](app/manage.py) | 등급 변경, 데모 계정 (터미널 전용) |
| [app/auth.py](app/auth.py) | JWT 발급과 검증 |
| [app/documents.py](app/documents.py) | 가짜 문서 청크 |
| [app/search.py](app/search.py) | 권한 필터와 검색 |
| [app/answer.py](app/answer.py) | 근거로 답변 만들기 (Claude 또는 이어 붙이기) |
| [app/main.py](app/main.py) | API 5개와 화면 연결 |
| [app/index.html](app/index.html) | 사용자 화면 (회원가입, 로그인, 질문, 문서 열기) |
| [tests/test_app.py](tests/test_app.py) | 위 약속들을 확인하는 테스트 |

로그인·가입 횟수 제한, 이메일 확인, 비밀번호 재설정, 토큰 갱신, 접근 기록은 단순하게 보이려고 뺐습니다. 실제 서비스라면 필요합니다.
