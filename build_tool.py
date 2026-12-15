import os
import re
import json
from datetime import datetime
from google import genai

API_KEY = os.environ.get("GEMINI_API_KEY")
ADSENSE_ID = "ca-pub-2750483885140323"
PUB_RAW = "pub-2750483885140323"
TOPIC = os.environ.get("TOOL_TOPIC", "").strip()
CATEGORY = os.environ.get("TOOL_CATEGORY", "생활·부동산").strip()
CUSTOM_SLUG = os.environ.get("TOOL_SLUG", "").strip()
SITE_URL = "https://bebegram.com"

if not API_KEY:
    raise ValueError("GEMINI_API_KEY 시크릿이 설정되지 않았습니다.")
if not TOPIC:
    raise ValueError("생성할 도구/게임 주제를 입력해 주세요.")

client = genai.Client(api_key=API_KEY)


def call_gemini(prompt: str) -> str:
    # 최신 모델 우선 호출 (3.5-flash -> 3.5-flash-lite 순 자동 폴백)
    for model_name in ["gemini-3.5-flash", "gemini-3.5-flash-lite"]:
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=prompt,
            )
            print(f"[모델 사용] {model_name}")
            return resp.text.strip()
        except Exception as e:
            print(f"[{model_name} 호출 실패, 다음 모델 시도] {e}")
    raise RuntimeError("사용 가능한 Gemini 모델 호출에 모두 실패했습니다.")


adsense_script = (
    f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADSENSE_ID}" '
    f'crossorigin="anonymous"></script>'
)

meta_prompt = f"""
다음 웹 도구/미니게임 주제에 맞는 SEO 메타 정보를 JSON 형식으로만 반환해줘.
주제: {TOPIC}
카테고리: {CATEGORY}

반드시 아래 키만 가진 순수 JSON으로 응답해:
{{
  "slug": "영문소문자와-하이픈만-사용한-짧은-url-슬러그 (예: ladder-game, annual-leave-calc)",
  "title": "클릭을 부르는 명확한 한글 도구 제목 (32자 이내)",
  "short_desc": "메인 카드에 들어갈 한 줄 핵심 설명 (45자 이내)",
  "emoji": "주제에 어울리는 이모지 1개"
}}
"""

raw_meta = call_gemini(meta_prompt)
raw_meta = re.sub(r"^```json\s*|^```\s*|\s*```$", "", raw_meta, flags=re.MULTILINE).strip()
meta = json.loads(raw_meta)

slug = CUSTOM_SLUG if CUSTOM_SLUG else meta["slug"]
slug = re.sub(r"[^a-z0-9\-]", "", slug.lower()).strip("-") or f"tool-{datetime.now().strftime('%Y%m%d%H%M')}"
title = meta["title"]
short_desc = meta["short_desc"]
emoji = meta.get("emoji", "⚡")

page_url = f"{SITE_URL}/tools/{slug}/"

html_prompt = f"""
당신은 최고의 프론트엔드 웹 개발자이자 구글 테크니컬 SEO 전문가입니다.
아래 주제로 스마트폰 모바일 화면에서 즉시 완벽하게 작동하는 단일 HTML5 웹페이지(`index.html`) 전체 코드를 작성하세요.

- 주제: {TOPIC}
- 제목: {title}
- 카테고리: {CATEGORY}
- 정식 URL (canonical): {page_url}

[필수 구현 요구사항]
1. 외부 유료 API나 서버 없이 순수 HTML5 + 모던 CSS3 + Vanilla JavaScript만으로 100% 에러 없이 즉시 작동해야 합니다.
2. 상단 네비게이션 바에 '← 베베그램 홈으로 모든 도구 보기' 링크(`href="/"`)를 깔끔하게 배치하세요.
3. 주제가 '복불복·게임'인 경우:
   - Canvas 애니메이션, Web Audio API 효과음(ON/OFF 가능), 진동(지원 시), 참가자/벌칙 직접 입력, 긴장감 넘치는 연출과 다시 하기 버튼을 완벽하게 구현하세요.
4. 주제가 '계산기·변환기·유틸·작명기'인 경우:
   - 풍부한 내장 데이터베이스/로직과 최신 대한민국 기준(2026년 기준)을 정확히 반영하고, 직관적인 필터/입력창, 예시 값 원클릭 버튼, 깔끔한 결과 카드 및 복사/저장 기능, 상세 기준표를 제공하세요.
5. 구글 애드센스 승인 및 상위 노출(SEO)을 위해 도구/게임 바로 아래쪽에 풍부한 정보성 콘텐츠(1,500자 이상 분량)를 반드시 포함하세요:
   - 상세 사용 방법 및 실전 활용 팁
   - 관련 계산 공식 / 원리 / 기준표 정리 (HTML `<table>` 활용)
   - 자주 묻는 질문 (FAQ 5개)
6. `<head>` 안에 `<title>`, `<meta name="description">`, `<link rel="canonical" href="{page_url}">`, Open Graph 태그, 그리고 FAQPage JSON-LD 구조화 데이터를 포함하세요.
7. `<head>` 끝나기 직전에 정확히 `<!-- ADSENSE_SLOT -->` 주석을 한 줄 넣어주세요.
8. 마크다운 코드블록(```html) 없이 순수하게 `<!DOCTYPE html>`로 시작해서 `</html>`로 끝나는 코드만 출력하세요.
"""

html_code = call_gemini(html_prompt)
html_code = re.sub(r"^```html\s*|^```\s*|\s*```$", "", html_code, flags=re.MULTILINE).strip()

if "<!-- ADSENSE_SLOT -->" in html_code:
    html_code = html_code.replace("<!-- ADSENSE_SLOT -->", adsense_script)
else:
    html_code = html_code.replace("</head>", f"  {adsense_script}\n</head>")

out_dir = os.path.join("tools", slug)
os.makedirs(out_dir, exist_ok=True)
out_file = os.path.join(out_dir, "index.html")
with open(out_file, "w", encoding="utf-8") as f:
    f.write(html_code)

index_path = "index.html"
if os.path.exists(index_path):
    with open(index_path, "r", encoding="utf-8") as f:
        index_html = f.read()

    card_html = f"""      <a class="tool-card" href="/tools/{slug}/" data-cat="{CATEGORY}">
        <span class="badge">{CATEGORY}</span>
        <h3>{emoji} {title}</h3>
        <p>{short_desc}</p>
      </a>"""

    pattern = rf'\s*<a class="tool-card" href="/tools/{re.escape(slug)}/"[\s\S]*?</a>'
    if re.search(pattern, index_html):
        index_html = re.sub(pattern, "\n" + card_html, index_html)
    elif "<!-- TOOLS_LIST_START -->" in index_html:
        index_html = index_html.replace(
            "<!-- TOOLS_LIST_START -->",
            f"<!-- TOOLS_LIST_START -->\n{card_html}"
        )

    with open(index_path, "w", encoding="utf-8") as f:
        f.write(index_html)

with open("CNAME", "w", encoding="utf-8") as f:
    f.write("bebegram.com\n")

with open("ads.txt", "w", encoding="utf-8") as f:
    f.write(f"google.com, {PUB_RAW}, DIRECT, f08c47fec0942fa0\n")

urls = [f"{SITE_URL}/"]
if os.path.exists("tools"):
    for name in sorted(os.listdir("tools")):
        if os.path.exists(os.path.join("tools", name, "index.html")):
            urls.append(f"{SITE_URL}/tools/{name}/")

today = datetime.utcnow().strftime("%Y-%m-%d")
sitemap_items = "\n".join([
    f"  <url>\n    <loc>{u}</loc>\n    <lastmod>{today}</lastmod>\n  </url>"
    for u in urls
])
sitemap_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="[http://www.sitemaps.org/schemas/sitemap/0.9](http://www.sitemaps.org/schemas/sitemap/0.9)">
{sitemap_items}
</urlset>
"""
with open("sitemap.xml", "w", encoding="utf-8") as f:
    f.write(sitemap_xml)

with open("robots.txt", "w", encoding="utf-8") as f:
    f.write(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n")

print(f"[성공] {page_url} 생성 및 사이트맵 갱신 완료!")
