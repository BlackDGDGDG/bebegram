import os
import re
import json
import time
import zlib
import struct
import urllib.parse
import urllib.request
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
SUGGEST_BASE = "https" + "://suggestqueries.google.com/complete/search"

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


def extract_tool_seed_queries(raw_topic: str) -> list:
    """긴 도구 기획 프롬프트에서 실제 사용자가 검색할 핵심 시드 키워드 조합 추출"""
    # 괄호/대괄호 이전의 메인 주제부 우선 확보
    head_part = re.split(r"[\(\[]", raw_topic, maxsplit=1)[0] cleaned = re.sub(r"[·/,\-&+]+", " ", head_part) cleaned = re.sub(r"\b(?:및\vert{}또는\vert{}기반\vert{}전용\vert{}무료\vert{}온라인\vert{}도구\vert{}시스템\vert{}발급)\b", " ", cleaned) tokens = [t.strip() for t in cleaned.split() if len(t.strip()) >= 1]      if not tokens: fallback = re.sub(r"\([^)]*\)\vert{}\[[^\]]*\]", " ", raw_topic)
        tokens = [t.strip() for t in fallback.split() if len(t.strip()) >= 2]

    # 도구형 수식어를 뺀 순수 주제 어근 추출
    core_tokens = [
        t for t in tokens
        if t not in ("계산기", "비교기", "측정기", "변환기", "환산기", "시뮬레이터", "생성기", "추첨기")
    ]

    seeds = []

    def add_seed(s: str):
        s = re.sub(r"\s+", " ", s).strip()
        if len(s) >= 2 and s not in seeds:
            seeds.append(s)

    if tokens:
        add_seed(" ".join(tokens[:4]))
        if len(tokens) >= 3:
            add_seed(" ".join(tokens[:3]))
        if len(tokens) >= 2:
            add_seed(" ".join(tokens[:2]))

    if core_tokens:
        core_2 = " ".join(core_tokens[:2])
        core_1 = core_tokens[0]
        add_seed(core_2)
        add_seed(f"{core_2} 계산기")
        add_seed(f"{core_2} 계산")
        add_seed(f"{core_2} 공식")
        add_seed(f"{core_2} 기준")
        if len(core_tokens) >= 3:
            add_seed(f"{core_tokens[0]} {core_tokens[2]} 계산")
        add_seed(f"{core_1} 계산기")

    return seeds[:10]


def fetch_google_autocomplete(raw_topic: str, max_results: int = 20) -> list:
    """외부 패키지 없이 구글 한국어 실시간 자동완성 검색어를 수집"""
    if not raw_topic:
        return []

    seeds = extract_tool_seed_queries(raw_topic)
    collected = []
    seen_lower = set()

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8",
    }

    for seed in seeds:
        if len(collected) >= max_results:
            break
        encoded = urllib.parse.quote(seed)
        url = f"{SUGGEST_BASE}?client=firefox&hl=ko&gl=kr&q={encoded}"
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=5) as resp:
                payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
                suggestions = payload[1] if isinstance(payload, list) and len(payload) > 1 else []
                for item in suggestions:
                    if not isinstance(item, str):
                        continue
                    kw = re.sub(r"\s+", " ", item).strip()
                    # 특정 연도 포함 키워드는 브랜드 원칙(무연도)에 맞춰 제외
                    if len(kw) < 2 or re.search(r"202[0-9]\s*년?", kw):
                        continue
                    norm = kw.lower()
                    if norm not in seen_lower:
                        seen_lower.add(norm)
                        collected.append(kw)
                        if len(collected) >= max_results:
                            break
        except Exception as e:
            print(f"[자동완성 조회 건너뜀] '{seed}': {e}", flush=True)
        time.sleep(0.15)

    print(f"[구글 실시간 자동완성 수집 완료 ({len(collected)}개)]: {collected}", flush=True)
    return collected


def _make_b_icon_png_bytes(size: int) -> bytes:
    """외부 패키지(Pillow) 없이 순수 표준 라이브러리만으로 로열블루(#2563eb) 배경 + 흰색 B PNG 바이너리 생성"""
    bg = (37, 99, 235, 255)
    fg = (255, 255, 255, 255)
    clear = (0, 0, 0, 0)

    corner_r = size * 0.18
    raw_rows = bytearray()

    for py in range(size):
        raw_rows.append(0)
        ny = py / float(size)
        for px in range(size):
            nx = px / float(size)

            dx = max(corner_r - px, 0.0, px - (size - 1 - corner_r))
            dy = max(corner_r - py, 0.0, py - (size - 1 - corner_r))
            if dx * dx + dy * dy > corner_r * corner_r:
                raw_rows.extend(clear)
                continue

            is_b = False
            if 0.22 <= ny <= 0.78 and 0.28 <= nx <= 0.73:
                if nx <= 0.41:
                    is_b = True
                elif nx <= 0.56 and (ny <= 0.33 or 0.445 <= ny <= 0.555 or ny >= 0.67):
                    is_b = True
                else:
                    ux = (nx - 0.55) / 0.155
                    uy = (ny - 0.368) / 0.148
                    ud = ux * ux + uy * uy
                    if nx >= 0.53 and 0.21 <= ny <= 0.52 and ud <= 1.0:
                        ix = (nx - 0.53) / 0.068
                        iy = (ny - 0.388) / 0.058
                        if ix * ix + iy * iy > 1.0 or nx < 0.53:
                            is_b = True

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


def build_model_candidates() -> list:
    """계정에서 사용 가능한 고성능 텍스트 모델을 조회해 코드 품질이 높은 순(Flash/Pro 우선, Lite 후순위)으로 정렬"""
    preferred = [
        "gemini-3.8-flash",
        "gemini-3.7-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash",
        "gemini-3.5-pro",
        "gemini-2.5-flash",
        "gemini-2.5-pro",
    ]
    available = set()
    try:
        for m in client.models.list():
            name = getattr(m, "name", "").replace("models/", "")
            methods = getattr(m, "supported_actions", None) or getattr(m, "supported_generation_methods", None) or []
            if methods and "generateContent" not in methods:
                continue
            if not name.startswith("gemini-"):
                continue
            if any(skip in name for skip in ["tts", "image", "embedding", "vision", "veo", "aqa", "audio", "live", "banana"]):
                continue
            available.add(name)
    except Exception as e:
        print(f"[모델 목록 조회 건너뜀] 기본 후보 목록을 사용합니다: {e}")

    candidates = [m for m in preferred if (not available or m in available)]
    extras = sorted(
        [
            m for m in available
            if m not in candidates
            and ("flash" in m or "pro" in m)
            and "lite" not in m
            and not m.startswith("gemini-1.")
            and not m.startswith("gemini-2.0")
        ],
        reverse=True,
    )
    candidates.extend(extras)

    # 최후 폴백으로만 lite 추가
    for fallback in ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite"]:
        if not available or fallback in available:
            if fallback not in candidates:
                candidates.append(fallback)

    return candidates or ["gemini-3.5-flash", "gemini-3.5-pro", "gemini-2.5-flash"]


MODEL_CANDIDATES = build_model_candidates()
print(f"[활성 모델 호출 순서]: {MODEL_CANDIDATES}")


def call_gemini(prompt: str) -> str:
    wait_schedule = [15, 30, 45, 60]

    for attempt, wait_sec in enumerate(wait_schedule, start=1):
        for model_name in MODEL_CANDIDATES:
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
                if "404" in err_msg or "NOT_FOUND" in err_msg or "limit: 0" in err_msg:
                    continue
                time.sleep(4)
        print(f"[서버 혼잡 대기] {wait_sec}초 후 다시 시도합니다...")
        time.sleep(wait_sec)

    raise RuntimeError("구글 API 서버 혼잡이 지속되어 호출에 실패했습니다.")


STYLE_GUIDE = """
[절대 준수 브랜드 & 디자인 원칙 - 위반 금지]
1. 연도 표기 전면 금지: 제목, 본문, 기준표, 푸터, 메타태그 등 페이지 내 어디에도 특정 연도(예: 2024년, 2025년, 2026년 등)를 절대 기재하지 마세요. 대신 '현행 기준', '최신 기준' 등으로 자연스럽게 서술하세요. (단, 사용자가 날짜를 직접 선택·입력하는 날짜 입력 필드는 예외)
2. 이모티콘/이모지 전면 금지: 제목, 버튼, 배지, 리스트, 결과창, 설명글 어디에도 유니코드 이모티콘이나 장식용 기호를 단 하나도 넣지 마세요.
3. 미완성 기능·임시 문구 절대 금지 (애드센스 품질 원칙):
   - 페이지 내 버튼, 토스트 알림, 안내문 어디에도 '준비중', '개발중', '추후 제공', '지원 예정' 같은 미완성 문구를 절대 넣지 마세요.
   - 이미지 저장, 공유, 복사, 차트 등 화면에 노출한 모든 버튼은 외부 유료 라이브러리 없이 순수 Vanilla JS / HTML5 Canvas 2D API / Web Share & Clipboard API로 100% 실제 작동하게 완성하세요.
4. 세련되고 정제된 핀테크 스타일 UI 및 문체 (No-AI Look):
   - 원색 그라데이션, 과도한 그림자, 느낌표 남발 등 전형적인 AI 생성 웹페이지 느낌을 철저히 배제하세요.
   - 깨끗한 쿨그레이 배경(`#f8fafc`), 화이트 카드(`#ffffff`), 정갈한 보더(`1px solid #e2e8f0`), 짙은 슬레이트 본문(`#0f172a`)을 베이스로 하되, 카드 상단 보더(`border-top: 3px solid #2563eb`), 주요 실행 버튼·활성 탭·핵심 결과값·배지에는 선명한 로열 인디고 블루(`#2563eb`, 호버 `#1d4ed8`, 소프트 배경 `#eff6ff`, 소프트 보더 `#bfdbfe`)로 확실한 시각적 포인트를 주세요.
   - 상단 네비게이션 바 좌측에는 '← 베베그램 툴박스 홈'(`href="/"`) 링크를, 우측에는 'Bebegram Toolbox' 필 배지를 통일감 있게 배치하세요.
   - 본문은 과장된 홍보 문구 없이 간결하고 신뢰감 있는 실무형 문체로 작성하세요.
5. 조회/계산 버튼 클릭 전 자동 결과 출력 금지 및 초기 빈칸 원칙:
   - 모든 숫자·텍스트 입력칸은 초기값을 빈칸(`value=""`)으로 두고 회색 `placeholder` 예시만 표시하세요. (단, 슬라이더·탭 선택형 UI나 공유 URL 쿼리 파라미터로 진입한 경우는 예외)
   - 입력칸 아래에 불필요하게 중복되는 파란색 보조 숫자나 '원' 단위 텍스트를 생성하지 마세요.
   - 일반 입력 시에는 페이지 첫 진입이나 입력 도중에 결과를 미리 계산해 보여주지 말고, 사용자가 실행 버튼을 눌렀을 때만 결과를 산출해 표시하세요.
6. 모바일 가로 스크롤 및 표(`<table>`) 우측 잘림 원천 차단:
   - 모든 요소에 `box-sizing: border-box`를 적용하고 `html, body`에 `overflow-x: hidden`을 지정해 모바일 좌우 흔들림을 막으세요.
   - 768px 이하 모바일 화면에서 결과 요약 카드는 반드시 1열 세로 스택(`grid-template-columns: 1fr`)으로 배치하고 금액 숫자는 `white-space: nowrap`으로 한 줄에 또렷하게 표시하세요.
   - 결과 상세 비교표와 하단 가이드 기준표를 포함한 모든 HTML `<table>`에는 `width: 100%; table-layout: fixed; border-collapse: collapse;`를 기본 적용하세요. 셀 안의 부가 설명(예: `(대출 2,000만원)`, `(이자)`, `(세후)`)은 금액 옆에 한 줄로 길게 붙이지 말고 `<br><span style="font-size:11.5px; color:#64748b;">...</span>`처럼 줄바꿈 분리하고, 640px 이하 모바일에서는 셀 패딩(`8px 6px`)과 폰트 크기(`12.5px~13px`)를 컴팩트하게 줄여 가로 스크롤이나 우측 잘림 없이 한 화면 폭 안에 모든 열이 들어오게 설계하세요.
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

    # 부분 수정 시에도 기존 <title> 또는 TOPIC 기준으로 구글 자동완성 키워드 보조 수집
    title_match = re.search(r"<title>([^<]+)</title>", current_html, flags=re.IGNORECASE)
    seed_for_edit = TOPIC if TOPIC else (title_match.group(1) if title_match else slug.replace("-", " "))
    edit_autocomplete = fetch_google_autocomplete(seed_for_edit, max_results=15)
    edit_kw_note = (
        f"\n[참고용 실시간 구글 자동완성 검색어]: {', '.join(edit_autocomplete)}\n"
        "(가이드 소제목이나 FAQ 문구를 다듬을 일이 있다면 위 실제 검색어를 자연스럽게 활용하세요.)\n"
        if edit_autocomplete else ""
    )

    edit_prompt = f"""
당신은 수석 프로덕트 디자이너이자 프론트엔드 엔지니어입니다.
아래는 현재 서비스 중인 `{page_url}` 웹페이지의 HTML 코드입니다.

{STYLE_GUIDE}
{edit_kw_note}
[작업 지침]
1. 기존 페이지의 핵심 기능, SEO 구조화 데이터, 애드센스 스크립트는 유지하면서 아래 [사용자 수정 요청사항]과 위의 [절대 준수 브랜드 & 디자인 원칙]을 완벽하게 반영하세요.
2. 기존 코드에 남아 있는 특정 연도 표기, 이모지, 혹은 '준비중' 같은 미완성 문구가 있다면 이번 수정 시 모두 제거하고 완전 작동 코드로 교체하세요.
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
    # 1. 실시간 구글 자동완성 검색어 먼저 수집
    autocomplete_kws = fetch_google_autocomplete(TOPIC, max_results=20)
    autocomplete_meta_block = (
        f"\n실시간 구글 자동완성 검색어 참고: {', '.join(autocomplete_kws)}\n"
        "- 사용자가 실제로 가장 많이 찾는 핵심 검색 표현을 title과 short_desc에 자연스럽게 반영하세요."
        if autocomplete_kws else ""
    )

    meta_prompt = f"""
다음 웹 유틸리티 주제에 맞는 SEO 메타 정보를 JSON 형식으로만 반환하세요.
주제: {TOPIC}
카테고리: {CATEGORY}{autocomplete_meta_block}

[규칙]
- 특정 연도(2025, 2026 등) 절대 기재 금지
- 이모티콘/이모지 절대 사용 금지
- 과장된 수식어 없이 간결하고 정제된 명사형/실무형 문장 사용

반드시 아래 키만 가진 순수 JSON으로 응답하세요:
{{
  "slug": "영문소문자와-하이픈만-사용한-짧은-url-슬러그 (예: ladder-game, moving-settlement)",
  "title": "정제되고 검색 친화적인 한글 도구 제목 (28자 이내, 연도 및 이모지 금지)",
  "short_desc": "메인 카드에 들어갈 핵심 기능 및 검색 키워드 요약 (45자 이내, 연도 및 이모지 금지)"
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

    autocomplete_html_block = (
        "\n[실시간 구글 자동완성 연관 검색어 데이터 - SEO 필수 반영]\n"
        f"실제 구글 검색창 자동완성 목록: {', '.join(autocomplete_kws)}\n"
        "- `<head>`의 `<title>`, `<meta name=\"description\">`, `<meta name=\"keywords\">`에 위 자동완성 핵심 구문과 동의어를 자연스럽게 녹여 작성하세요.\n"
        "- 하단 1,500자 가이드 섹션의 각 `<h2>`, `<h3>` 소제목과 실무 FAQ 5개 질문(`Q.`)을 구성할 때 위 자동완성 검색어를 적극 포함해 롱테일 검색 유입을 포획하세요.\n"
        if autocomplete_kws else ""
    )

    html_prompt = f"""
당신은 수석 프로덕트 디자이너이자 프론트엔드 엔지니어, 테크니컬 SEO 전문가입니다.
아래 주제로 모바일과 데스크톱 모두에서 완벽하게 작동하는 단일 HTML5 웹페이지(`index.html`) 전체 코드를 작성하세요.

- 주제: {TOPIC}
- 제목: {title}
- 카테고리: {CATEGORY}
- 정식 URL (canonical): {page_url}

{STYLE_GUIDE}
{autocomplete_html_block}
[기능 및 구조 요구사항]
1. 외부 유료 API나 서버 의존성 없이 순수 HTML5 + 정제된 CSS3 + Vanilla JavaScript만으로 오류 없이 즉시 작동해야 합니다.
2. 주제가 '복불복·게임'인 경우:
   - 모던하고 절제된 그래픽의 애니메이션, 참가자/항목 태그형 추가 및 개별 삭제, 결과 요약 및 재설정 기능을 매끄럽게 구현하세요.
3. 주제가 '계산기·변환기·유틸'인 경우:
   - 정확한 수학·실무 로직을 반영하고, 금액 입력 시 천 단위 콤마 자동 포맷팅, 초기화 버튼, 정돈된 결과 카드 및 항목별 상세 내역 표(`table-layout: fixed` 필수), 결과 텍스트 원클릭 복사(및 요청 시 Canvas 기반 실제 PNG 이미지 다운로드) 기능을 제공하세요.
4. 검색엔진 최적화 및 정보 가치를 위해 도구 하단에 정제된 가이드 섹션(1,500자 이상)을 포함하세요:
   - 이용 방법 및 입력 항목별 기준 안내 (실제 구글 자동완성 키워드를 포함한 `<h2>`, `<h3>` 소제목 구성)
   - 산출 공식 및 참고 기준 데이터 표 (모바일 우측 잘림 없는 깔끔한 보더 스타일의 HTML `<table>`)
   - 자주 묻는 질문 (구글 자동완성 연관 의도를 반영한 실무적인 FAQ 5개)
5. `<head>` 안에 `<title>`, `<meta name="description">`, `<meta name="keywords">`, `<link rel="canonical" href="{page_url}">`, Open Graph 태그, FAQPage JSON-LD 구조화 데이터를 포함하세요. (JSON-LD와 메타태그에도 연도와 이모지는 절대 넣지 마세요.)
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
for policy_page in ["privacy.html", "terms.html", "about.html"]:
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
