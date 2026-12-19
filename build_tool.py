import os
import re
import json
import time
import zlib
import struct
from pathlib import Path
from datetime import datetime, timezone
from google import genai

API_KEY = os.environ.get("GEMINI_API_KEY")
ADSENSE_ID = "ca-pub-2750483885140323"
PUB_RAW = "pub-2750483885140323"
TOPIC = os.environ.get("TOOL_TOPIC", "").strip()
CATEGORY = os.environ.get("TOOL_CATEGORY", "생활·부동산").strip()
CUSTOM_SLUG = os.environ.get("TOOL_SLUG", "").strip()
EDIT_INSTRUCTION = os.environ.get("EDIT_INSTRUCTION", "").strip()

# 채팅 복사 시 마크다운 링크 자동 변환 방지용 문자열 분리
SITE_URL = "https" + "://bebegram.com"
SITEMAP_NS = "http" + "://www.sitemaps.org/schemas/sitemap/0.9"
SVG_NS = "http" + "://www.w3.org/2000/svg"
ADSENSE_SRC = "https" + f"://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADSENSE_ID}"

FAVICON_TAGS = (
    '  <link rel="icon" href="/favicon.ico" sizes="48x48">\n'
    '  <link rel="icon" type="image/svg+xml" href="/favicon.svg">\n'
    '  <link rel="icon" type="image/png" sizes="192x192" href="/favicon.png">\n'
    '  <link rel="apple-touch-icon" sizes="180x180" href="/favicon.png">'
)

STANDARD_FOOTER = """<!-- BBG_FOOTER_START -->
<style id="bbg-footer-style">
  .bbg-site-footer {
    margin-top: 48px !important;
    padding: 28px 16px 36px !important;
    background: transparent !important;
    border-top: 1px solid #e2e8f0 !important;
    color: #64748b !important;
    text-align: center !important;
    font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Malgun Gothic", sans-serif !important;
    font-size: 13px !important;
    line-height: 1.6 !important;
    box-shadow: none !important;
  }
  .bbg-site-footer .bbg-footer-inner {
    max-width: 960px;
    margin: 0 auto;
  }
  .bbg-site-footer .bbg-footer-links {
    display: flex;
    justify-content: center;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px 14px;
    margin-bottom: 10px;
  }
  .bbg-site-footer .bbg-footer-links a {
    color: #475569 !important;
    text-decoration: none !important;
    font-weight: 500 !important;
    font-size: 13.5px !important;
  }
  .bbg-site-footer .bbg-footer-links a.bbg-privacy-link {
    color: #0f172a !important;
    font-weight: 600 !important;
  }
  .bbg-site-footer .bbg-footer-links a:hover {
    color: #2563eb !important;
    text-decoration: underline !important;
  }
  .bbg-site-footer .bbg-footer-divider {
    color: #cbd5e1 !important;
    font-size: 12px !important;
    user-select: none;
  }
  .bbg-site-footer .bbg-footer-notice {
    margin: 0 0 4px 0 !important;
    color: #64748b !important;
    font-size: 12.5px !important;
  }
  .bbg-site-footer .bbg-footer-copy {
    margin: 0 !important;
    color: #94a3b8 !important;
    font-size: 12px !important;
  }
</style>
<footer class="bbg-site-footer">
  <div class="bbg-footer-inner">
    <nav class="bbg-footer-links" aria-label="사이트 하단 메뉴">
      <a href="/">베베그램 툴박스 홈</a>
      <span class="bbg-footer-divider">|</span>
      <a href="/privacy.html" class="bbg-privacy-link">개인정보처리방침</a>
      <span class="bbg-footer-divider">|</span>
      <a href="/terms.html">이용약관</a>
    </nav>
    <p class="bbg-footer-notice">본 사이트에서 제공하는 계산 및 시뮬레이션 결과는 참고용이며 법적 효력을 갖지 않습니다.</p>
    <p class="bbg-footer-copy">&copy; Bebegram Toolbox. All rights reserved.</p>
  </div>
</footer>
<!-- BBG_FOOTER_END -->"""

if not API_KEY:
    raise ValueError("GEMINI_API_KEY 시크릿이 설정되지 않았습니다.")

client = genai.Client(api_key=API_KEY)

EMOJI_PATTERN = re.compile(
    "["
    "\U0001F300-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0001F1E0-\U0001F1FF"
    "]+",
    flags=re.UNICODE,
)


def strip_emojis(text: str) -> str:
    return EMOJI_PATTERN.sub("", text)


def _make_b_icon_png_bytes(size: int) -> bytes:
    """외부 패키지(Pillow) 없이 순수 표준 라이브러리만으로 로열블루(#2563eb) 배경 + 흰색 B PNG 바이너리 생성"""
    bg = (37, 99, 235, 255)
    fg = (255, 255, 255, 255)
    clear = (0, 0, 0, 0)

    corner_r = size * 0.18
    raw_rows = bytearray()

    for py in range(size):
        raw_rows.append(0)  # PNG filter type 0
        ny = py / float(size)
        for px in range(size):
            nx = px / float(size)

            # 둥근 사각형 마스크 판정
            dx = max(corner_r - px, 0.0, px - (size - 1 - corner_r))
            dy = max(corner_r - py, 0.0, py - (size - 1 - corner_r))
            if dx * dx + dy * dy > corner_r * corner_r:
                raw_rows.extend(clear)
                continue

            # 대문자 'B' 지오메트리 렌더링 (정중앙 굵은 산세리프 비율)
            is_b = False
            if 0.22 <= ny <= 0.78 and 0.28 <= nx <= 0.73:
                # 좌측 세로 기둥
                if nx <= 0.41:
                    is_b = True
                # 상·중·하 가로 획 (우측 둥근 부분 전까지)
                elif nx <= 0.56 and (ny <= 0.33 or 0.445 <= ny <= 0.555 or ny >= 0.67):
                    is_b = True
                else:
                    # 상단 반원 루프 (중심 0.55, 0.365)
                    ux = (nx - 0.55) / 0.155
                    uy = (ny - 0.368) / 0.148
                    ud = ux * ux + uy * uy
                    if nx >= 0.53 and 0.21 <= ny <= 0.52 and ud <= 1.0:
                        ix = (nx - 0.53) / 0.068
                        iy = (ny - 0.388) / 0.058
                        if ix * ix + iy * iy > 1.0 or nx < 0.53:
                            is_b = True

                    # 하단 반원 루프 (중심 0.56, 0.632)
                    lx = (nx - 0.56) / 0.17
                    ly = (ny - 0.632) / 0.152
                    ld = lx * lx + ly * ly
                    if nx >= 0.53 and 0.48 <= ny <= 0.79 and ld <= 1.0:
                        ix2 = (nx - 0.535) / 0.08
                        iy2 = (ny - 0.612) / 0.062
                        if ix2 * ix2 + iy2 * iy2 > 1.0 or nx < 0.535:
                            is_b = True

            raw_rows.extend(fg if is_b else bg)

    def png_chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    compressed = zlib.compress(bytes(raw_rows), 9)
    return (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", ihdr)
        + png_chunk(b"IDAT", compressed)
        + png_chunk(b"IEND", b"")
    )


def ensure_favicon_files():
    """구글 검색 파비콘 규격(48의 배수 PNG/ICO 및 벡터 SVG) 파일을 루트 경로에 자동 생성"""
    svg_code = (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 96 96" width="96" height="96">\n'
        '  <rect width="96" height="96" rx="18" fill="#2563eb"/>\n'
        '  <text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" '
        'fill="#ffffff" font-family="Arial, Pretendard, sans-serif" font-weight="800" font-size="60">B</text>\n'
        '</svg>\n'
    )
    Path("favicon.svg").write_text(svg_code, encoding="utf-8")

    png_192 = _make_b_icon_png_bytes(192)
    Path("favicon.png").write_bytes(png_192)

    png_48 = _make_b_icon_png_bytes(48)
    ico_header = struct.pack("<HHH", 0, 1, 1)
    ico_entry = struct.pack("<BBBBHHII", 48, 48, 0, 0, 1, 32, len(png_48), 22)
    Path("favicon.ico").write_bytes(ico_header + ico_entry + png_48)
    print("[파비콘 파일 확인] 루트 경로에 favicon.svg, favicon.png(192x192), favicon.ico(48x48) 생성 완료")


def inject_favicon_to_html(html_text: str) -> str:
    """기존 구형 favicon.jpg 등 모든 아이콘 태그를 제거하고 구글 검색 표준 파비콘 태그 4줄로 일괄 교체"""
    cleaned = re.sub(
        r'[ \t]*<link\b[^>]*\brel=["\'](?:shortcut\s+icon|icon|apple-touch-icon)["\'][^>]*>\r?\n?',
        "",
        html_text,
        flags=re.IGNORECASE,
    )
    if re.search(r"</head>", cleaned, flags=re.IGNORECASE):
        return re.sub(
            r"(</head>)",
            f"{FAVICON_TAGS}\n\\1",
            cleaned,
            count=1,
            flags=re.IGNORECASE,
        )
    return cleaned


def inject_standard_footer(html_text: str) -> str:
    """기존 제각각인 footer를 표준 푸터(개인정보처리방침·이용약관 포함)로 교체하거나 없으면 삽입"""
    if "<!-- BBG_FOOTER_START -->" in html_text:
        return re.sub(
            r"<!-- BBG_FOOTER_START -->[\s\S]*?<!-- BBG_FOOTER_END -->",
            STANDARD_FOOTER,
            html_text,
            count=1,
        )

    footer_matches = list(re.finditer(r"<footer\b[\s\S]*?</footer>", html_text, flags=re.IGNORECASE))
    if footer_matches:
        last_match = footer_matches[-1]
        return html_text[:last_match.start()] + STANDARD_FOOTER + html_text[last_match.end():]

    if re.search(r"</body>", html_text, flags=re.IGNORECASE):
        return re.sub(
            r"(</body>)",
            f"{STANDARD_FOOTER}\n\\1",
            html_text,
            count=1,
            flags=re.IGNORECASE,
        )
    return html_text + "\n" + STANDARD_FOOTER


def sync_all_existing_files(root_dir: str = "."):
    """레포지토리 내 모든 HTML 파일의 파비콘과 하단 표준 푸터를 일괄 동기화"""
    updated_files = []
    for html_path in Path(root_dir).rglob("*.html"):
        if any(part.startswith(".") for part in html_path.parts):
            continue

        original = html_path.read_text(encoding="utf-8")
        updated = inject_favicon_to_html(original)
        updated = inject_standard_footer(updated)

        if updated != original:
            html_path.write_text(updated, encoding="utf-8")
            updated_files.append(str(html_path))

    if updated_files:
        print(f"[전체 동기화 완료] 파비콘/표준 푸터 적용 ({len(updated_files)}개): {updated_files}")
    else:
        print("[동기화 확인] 모든 HTML 파일에 최신 파비콘과 표준 푸터가 이미 적용되어 있습니다.")


def call_gemini(prompt: str) -> str:
    models = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.5-pro"]
    wait_schedule = [15, 30, 45, 60, 90]

    for attempt, wait_sec in enumerate(wait_schedule, start=1):
        for model_name in models:
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                )
                if resp and resp.text:
                    print(f"[성공] {model_name} (시도 {attempt}회차)")
                    return resp.text.strip()
            except Exception as e:
                err_msg = str(e)
                print(f"[{model_name} 실패 - {attempt}회차] {err_msg}")
                if "404" in err_msg or "NOT_FOUND" in err_msg:
                    continue
                time.sleep(5)
        print(f"[서버 혼잡 대기] {wait_sec}초 후 다시 시도합니다...")
        time.sleep(wait_sec)

    raise RuntimeError("구글 API 서버 혼잡이 지속되어 호출에 실패했습니다.")


STYLE_GUIDE = """
[절대 준수 브랜드 & 디자인 원칙 - 위반 금지]
1. 연도 표기 전면 금지: 제목, 본문, 기준표, 푸터, 메타태그 등 페이지 내 어디에도 특정 연도(예: 2024년, 2025년, 2026년 등)를 절대 기재하지 마세요. 대신 '현행 기준', '최신 기준' 등으로 자연스럽게 서술하세요. (단, 사용자가 날짜를 직접 선택·입력하는 날짜 입력 필드는 예외)
2. 이모티콘/이모지 전면 금지: 제목, 버튼, 배지, 리스트, 결과창, 설명글 어디에도 유니코드 이모티콘이나 장식용 기호를 단 하나도 넣지 마세요.
3. 세련되고 정제된 핀테크 스타일 UI 및 문체 (No-AI Look):
   - 원색 그라데이션, 과도한 그림자, 느낌표 남발 등 전형적인 AI 생성 웹페이지 느낌을 철저히 배제하세요.
   - 깨끗한 쿨그레이 배경(`#f8fafc`), 화이트 카드(`#ffffff`), 정갈한 보더(`1px solid #e2e8f0`), 짙은 슬레이트 본문(`#0f172a`)을 베이스로 하되, 카드 상단 보더(`border-top: 3px solid #2563eb`), 주요 실행 버튼·활성 탭·핵심 결과값·배지에는 선명한 로열 인디고 블루(`#2563eb`, 호버 `#1d4ed8`, 소프트 배경 `#eff6ff`, 소프트 보더 `#bfdbfe`)로 확실한 시각적 포인트를 주세요.
   - 상단 네비게이션 바 좌측에는 '← 베베그램 툴박스 홈'(`href="/"`) 링크를, 우측에는 'Bebegram Toolbox' 필 배지를 통일감 있게 배치하세요.
   - 본문은 과장된 홍보 문구 없이 간결하고 신뢰감 있는 실무형 문체로 작성하세요.
4. 조회/계산 버튼 클릭 전 자동 결과 출력 금지 및 초기 빈칸 원칙:
   - 모든 숫자·텍스트 입력칸은 초기값을 빈칸(`value=""`)으로 두고 회색 `placeholder` 예시만 표시하세요.
   - 입력칸 아래에 불필요하게 중복되는 파란색 보조 숫자나 '원' 단위 텍스트를 생성하지 마세요.
   - 페이지 첫 진입 시나 입력 도중에는 결과를 미리 계산해 보여주지 말고, 사용자가 실행 버튼을 눌렀을 때만 결과를 산출해 표시하세요.
5. 모바일 가로 스크롤 원천 차단 및 1열 카드 배치:
   - 모든 요소에 `box-sizing: border-box`를 적용하고 `html, body`에 `overflow-x: hidden`을 지정해 모바일 좌우 흔들림을 막으세요.
   - 768px 이하 모바일 화면에서 결과 요약 카드는 반드시 1열 세로 스택(`grid-template-columns: 1fr`)으로 배치하고 금액 숫자는 `white-space: nowrap`으로 한 줄에 또렷하게 표시하세요.
   - 한글 텍스트와 버튼에는 `word-break: keep-all;`을 적용하고, 하단 버튼이 '초기화'와 '실행' 2개일 때는 `1 : 2` 이상의 비율로 메인 실행 버튼을 넓게 배치하세요.
"""

adsense_script = f'<script async src="{ADSENSE_SRC}" crossorigin="anonymous"></script>'

# 루트 파비콘 파일 3종(svg, png, ico) 항상 최신 보장
ensure_favicon_files()

existing_file = os.path.join("tools", CUSTOM_SLUG, "index.html") if CUSTOM_SLUG else ""
is_edit_mode = bool(EDIT_INSTRUCTION and CUSTOM_SLUG and os.path.exists(existing_file))
is_sync_only = TOPIC.lower() in ("", "동기화", "sync")

if is_edit_mode:
    print(f"[부분 수정 모드] 기존 {existing_file} 파일을 불러와 요청사항과 브랜드 원칙을 반영합니다.")
    slug = re.sub(r"[^a-z0-9\-]", "", CUSTOM_SLUG.lower()).strip("-")
    page_url = f"{SITE_URL}/tools/{slug}/"

    with open(existing_file, "r", encoding="utf-8") as f:
        current_html = f.read()

    edit_prompt = f"""
당신은 수석 프로덕트 디자이너이자 프론트엔드 엔지니어입니다.
아래는 현재 서비스 중인 `{page_url}` 웹페이지의 HTML 코드입니다.

{STYLE_GUIDE}

[작업 지침]
1. 기존 페이지의 핵심 기능, SEO 구조화 데이터, 애드센스 스크립트는 유지하면서 아래 [사용자 수정 요청사항]과 위의 [절대 준수 브랜드 & 디자인 원칙]을 완벽하게 반영하세요.
2. 기존 코드에 남아 있는 특정 연도 표기나 이모지가 있다면 이번 수정 시 모두 깔끔하게 제거하세요.
3. 생략 없이 곧바로 배포 가능한 완전한 단일 HTML5 코드(`<!DOCTYPE html>` ~ `</html>`)만 출력하세요. 마크다운 코드블록(```html)은 사용하지 마세요.

[사용자 수정 요청사항]
{EDIT_INSTRUCTION}

[현재 HTML 코드]
{current_html}
"""
    html_code = call_gemini(edit_prompt)
    html_code = re.sub(r"^```html\s*|^```\s*|\s*```$", "", html_code, flags=re.MULTILINE).strip()
    html_code = strip_emojis(html_code)

    if ADSENSE_ID not in html_code:
        html_code = html_code.replace("</head>", f"  {adsense_script}\n</head>")

    html_code = inject_favicon_to_html(html_code)
    html_code = inject_standard_footer(html_code)

    with open(existing_file, "w", encoding="utf-8") as f:
        f.write(html_code)

    print(f"[부분 수정 완료] {page_url} 업데이트 성공")

elif not is_sync_only:
    meta_prompt = f"""
다음 웹 유틸리티 주제에 맞는 SEO 메타 정보를 JSON 형식으로만 반환하세요.
주제: {TOPIC}
카테고리: {CATEGORY}

[규칙]
- 특정 연도(2025, 2026 등) 절대 기재 금지
- 이모티콘/이모지 절대 사용 금지
- 과장된 수식어 없이 간결하고 정제된 명사형/실무형 문장 사용

반드시 아래 키만 가진 순수 JSON으로 응답하세요:
{{
  "slug": "영문소문자와-하이픈만-사용한-짧은-url-슬러그 (예: ladder-game, moving-settlement)",
  "title": "정제되고 명확한 한글 도구 제목 (28자 이내, 연도 및 이모지 금지)",
  "short_desc": "메인 카드에 들어갈 핵심 기능 요약 (45자 이내, 연도 및 이모지 금지)"
}}
"""
    raw_meta = call_gemini(meta_prompt)
    raw_meta = re.sub(r"^```json\s*|^```\s*|\s*```$", "", raw_meta, flags=re.MULTILINE).strip()
    meta = json.loads(raw_meta)

    slug = CUSTOM_SLUG if CUSTOM_SLUG else meta["slug"]
    slug = re.sub(r"[^a-z0-9\-]", "", slug.lower()).strip("-") or f"tool-{datetime.now().strftime('%H%M%S')}"
    title = strip_emojis(meta["title"]).strip()
    short_desc = strip_emojis(meta["short_desc"]).strip()
    page_url = f"{SITE_URL}/tools/{slug}/"

    html_prompt = f"""
당신은 수석 프로덕트 디자이너이자 프론트엔드 엔지니어, 테크니컬 SEO 전문가입니다.
아래 주제로 모바일과 데스크톱 모두에서 완벽하게 작동하는 단일 HTML5 웹페이지(`index.html`) 전체 코드를 작성하세요.

- 주제: {TOPIC}
- 제목: {title}
- 카테고리: {CATEGORY}
- 정식 URL (canonical): {page_url}

{STYLE_GUIDE}

[기능 및 구조 요구사항]
1. 외부 유료 API나 서버 의존성 없이 순수 HTML5 + 정제된 CSS3 + Vanilla JavaScript만으로 오류 없이 즉시 작동해야 합니다.
2. 주제가 '복불복·게임'인 경우:
   - 모던하고 절제된 그래픽의 애니메이션, 참가자/항목 태그형 추가 및 개별 삭제, 결과 요약 및 재설정 기능을 매끄럽게 구현하세요.
3. 주제가 '계산기·변환기·유틸'인 경우:
   - 정확한 수학·실무 로직을 반영하고, 금액 입력 시 천 단위 콤마 자동 포맷팅, 초기화 버튼, 정돈된 결과 카드 및 항목별 상세 내역 표, 결과 텍스트 원클릭 복사 기능을 제공하세요.
4. 검색엔진 최적화 및 정보 가치를 위해 도구 하단에 정제된 가이드 섹션(1,500자 이상)을 포함하세요:
   - 이용 방법 및 입력 항목별 기준 안내
   - 산출 공식 및 참고 기준 데이터 표 (깔끔한 보더 스타일의 HTML `<table>`)
   - 자주 묻는 질문 (실무적인 FAQ 5개)
5. `<head>` 안에 `<title>`, `<meta name="description">`, `<link rel="canonical" href="{page_url}">`, Open Graph 태그, FAQPage JSON-LD 구조화 데이터를 포함하세요. (JSON-LD와 메타태그에도 연도와 이모지는 절대 넣지 마세요.)
6. `<head>` 끝나기 직전에 정확히 `<!-- ADSENSE_SLOT -->` 주석을 한 줄 넣어주세요.
7. 마크다운 코드블록(```html) 없이 순수하게 `<!DOCTYPE html>`로 시작해서 `</html>`로 끝나는 코드만 출력하세요.
"""
    html_code = call_gemini(html_prompt)
    html_code = re.sub(r"^```html\s*|^```\s*|\s*```$", "", html_code, flags=re.MULTILINE).strip()
    html_code = strip_emojis(html_code)

    if "<!-- ADSENSE_SLOT -->" in html_code:
        html_code = html_code.replace("<!-- ADSENSE_SLOT -->", adsense_script)
    else:
        html_code = html_code.replace("</head>", f"  {adsense_script}\n</head>")

    html_code = inject_favicon_to_html(html_code)
    html_code = inject_standard_footer(html_code)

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
        <h3>{title}</h3>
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

else:
    print("[동기화 전용 모드] 새 도구 생성 없이 사이트맵·파비콘·표준 푸터만 일괄 갱신합니다.")

# 기존 모든 HTML 파일에 파비콘 + 표준 푸터(개인정보처리방침·이용약관) 일괄 동기화
sync_all_existing_files(".")

with open("CNAME", "w", encoding="utf-8") as f:
    f.write("bebegram.com\n")

with open("ads.txt", "w", encoding="utf-8") as f:
    f.write(f"google.com, {PUB_RAW}, DIRECT, f08c47fec0942fa0\n")

urls = [f"{SITE_URL}/"]
for policy_page in ["privacy.html", "terms.html"]:
    if os.path.exists(policy_page):
        urls.append(f"{SITE_URL}/{policy_page}")

if os.path.exists("tools"):
    for name in sorted(os.listdir("tools")):
        if os.path.exists(os.path.join("tools", name, "index.html")):
            urls.append(f"{SITE_URL}/tools/{name}/")

today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
sitemap_items = "\n".join([
    f"  <url>\n    <loc>{u}</loc>\n    <lastmod>{today}</lastmod>\n  </url>"
    for u in urls
])
sitemap_xml = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    f'<urlset xmlns="{SITEMAP_NS}">\n'
    f'{sitemap_items}\n'
    '</urlset>\n'
)
with open("sitemap.xml", "w", encoding="utf-8") as f:
    f.write(sitemap_xml)

with open("robots.txt", "w", encoding="utf-8") as f:
    f.write(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n")

print("[성공] 작업 및 사이트맵 갱신 완료")
