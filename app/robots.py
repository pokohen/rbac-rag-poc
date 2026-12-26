"""검색 로봇과 AI 수집기 막기.

1. /robots.txt: "들어오지 마세요"라는 안내. 지키는 로봇만 지킵니다.
2. X-Robots-Tag: 주소를 알게 되더라도 검색 결과에 싣지 말라는 표시.
3. 이름을 밝힌 로봇은 아예 403으로 돌려보냅니다.

이름을 숨기고 브라우저인 척하는 로봇까지 막지는 못합니다. 상품과 대화는 로그인해야 보이므로,
그런 로봇도 로그인 화면까지만 볼 수 있습니다.
"""

import re

# robots.txt에만 쓰는 이름(Google-Extended, Applebot-Extended)도 있어 목록으로 적어 둡니다.
AI_BOTS = (
    "GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-User", "Claude-SearchBot", "anthropic-ai",
    "Google-Extended", "GoogleOther", "PerplexityBot", "Perplexity-User", "CCBot", "Bytespider", "Amazonbot",
    "Applebot", "Applebot-Extended", "meta-externalagent", "meta-externalfetcher", "FacebookBot", "cohere-ai",
    "Diffbot", "DuckAssistBot", "MistralAI-User", "YouBot", "AI2Bot", "Timpibot", "ImagesiftBot",
)
ROBOTS_TXT = "\n".join(["User-agent: *", *(f"User-agent: {name}" for name in AI_BOTS), "Disallow: /", ""])
HEADER = "noindex, nofollow, noarchive, nosnippet, noimageindex"

# 'bot'으로 끝나는 이름이 대부분입니다. CUBOT은 휴대폰 이름이라 뺍니다.
BOT = re.compile(
    r"(?<!cu)bot\b|crawler|spider|slurp|facebookexternalhit|yeti/|daum/|"
    + "|".join(re.escape(name) for name in AI_BOTS),
    re.IGNORECASE,
)


def is_bot(user_agent: str) -> bool:
    return bool(BOT.search(user_agent))
