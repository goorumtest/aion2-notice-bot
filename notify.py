"""AION2 공식 홈페이지 새 글 → 디스코드 웹훅 자동 게시.

공지 / 업데이트 / CM 아지트(CM노트) 세 게시판의 최신 글을 확인하고,
처음 보는 글이 있으면 디스코드 웹훅으로 카드(embed) 형태로 올린다.
이미 올린 글은 state.json 에 기록해서 다시 올리지 않는다.

환경변수
  DISCORD_WEBHOOK_URL : 디스코드 웹훅 주소 (필수, GitHub Secrets 에 저장)
  DRY_RUN=1           : 실제로 올리지 않고 출력만 (테스트용)
"""

import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api-community.plaync.com/aion2/board/{board}/article/search/moreArticle?isVote=true&moreSize=18&moreDirection=BEFORE&previousArticleId=0"
VIEW = "https://aion2.plaync.com/ko-kr/board/{path}/view?articleId={id}"

BOARDS = [
    {
        "key": "notice",
        "api": "notice_ko",
        "path": "notice",
        "label": "📢 공지",
        "color": 0xF2C96B,
        # 이 패턴과 맞는 제목은 올리지 않는다
        #  - 운영정책 위반 및 임시보호 계정들에 대한 게임 이용제한 안내 [355차]
        #  - AION2 정기점검 안내 / AION2 정기점검 사전 안내
        "exclude": [r"운영정책\s*위반.*이용\s*제한", r"정기\s*점검"],
    },
    {
        "key": "update",
        "api": "update_ko",
        "path": "update",
        "label": "🛠️ 업데이트",
        "color": 0x5BC0EB,
        "exclude": [],
    },
    {
        "key": "cm_story",
        "api": "cm_story_ko",
        "path": "cm_story",
        "label": "💬 CM노트",
        "color": 0xB18CFF,
        "exclude": [],
    },
]

STATE_FILE = Path(__file__).with_name("state.json")
KEEP_IDS = 200  # 게시판별로 기억해 둘 글 개수

HEADERS = {
    "User-Agent": "Mozilla/5.0 (aion2-notice-bot; +https://github.com)",
    "Accept": "application/json",
    "Origin": "https://aion2.plaync.com",
    "Referer": "https://aion2.plaync.com/",
}


def http_json(url, data=None, headers=None):
    body = None
    headers = dict(headers or HEADERS)
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method="POST" if body else "GET")
    with urllib.request.urlopen(req, timeout=20) as res:
        raw = res.read()
        return json.loads(raw) if raw else None


def fetch_articles(board):
    data = http_json(API.format(board=board["api"]))
    return data.get("contentList", []) if data else []


def clean_summary(text, limit=180):
    if not text:
        return ""
    text = html.unescape(text).replace("\xa0", " ")
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    # 본문 맨 앞의 머리 문구(예: "AION2 – Chapter 1. 빛과 장막의 경계") 제거
    text = re.sub(r"^AION2\s*[–-]\s*Chapter\s*\d+\..*?(?=안녕하세요)", "", text).strip()
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def is_excluded(board, title):
    return any(re.search(p, title) for p in board["exclude"])


def build_embed(board, article):
    title = article.get("title", "").strip()
    embed = {
        "author": {"name": board["label"]},
        "title": title[:256],
        "url": VIEW.format(path=board["path"], id=article["id"]),
        "color": board["color"],
        "footer": {"text": "AION2 공식 홈페이지"},
    }
    summary = clean_summary(article.get("summary"))
    if summary:
        embed["description"] = summary
    thumbs = article.get("thumbnailUrlList") or []
    if thumbs:
        # 썸네일(저화질) 대신 원본 이미지 주소 사용
        embed["image"] = {"url": thumbs[0].replace("/download_thumbnail/", "/download/")}
    posted = (article.get("timestamps") or {}).get("postedAt")
    if posted:
        embed["timestamp"] = posted
    return embed


def post_webhook(url, embed):
    payload = {"username": "AION2 소식", "embeds": [embed]}
    for attempt in range(3):
        try:
            http_json(url + ("&" if "?" in url else "?") + "wait=true", payload,
                      headers={"User-Agent": HEADERS["User-Agent"]})
            return
        except urllib.error.HTTPError as e:
            if e.code == 429:  # rate limit
                retry = float(json.loads(e.read() or b"{}").get("retry_after", 2))
                time.sleep(retry + 0.5)
                continue
            raise
    raise RuntimeError("webhook rate limited repeatedly")


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {}


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    webhook = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    dry_run = os.environ.get("DRY_RUN") == "1"
    if not webhook and not dry_run:
        print("DISCORD_WEBHOOK_URL 이 설정되지 않았습니다.", file=sys.stderr)
        return 1

    state = load_state()
    changed = False
    failures = 0

    for board in BOARDS:
        try:
            articles = fetch_articles(board)
        except Exception as e:  # 한 게시판이 실패해도 나머지는 계속
            print(f"[{board['key']}] 목록을 불러오지 못했습니다: {e}", file=sys.stderr)
            failures += 1
            continue

        seen = state.get(board["key"])
        ids = [a["id"] for a in articles if "id" in a]

        # 처음 실행: 지금 있는 글은 '이미 본 글'로만 기록하고 올리지 않는다
        if seen is None:
            state[board["key"]] = ids[:KEEP_IDS]
            changed = True
            print(f"[{board['key']}] 첫 실행 — 기존 글 {len(ids)}개를 기록만 했습니다.")
            continue

        seen_set = set(seen)
        new = [a for a in articles if a.get("id") and a["id"] not in seen_set]
        # 오래된 글부터 올린다
        new.sort(key=lambda a: (a.get("timestamps") or {}).get("postedEpoch", 0))

        for article in new:
            title = article.get("title", "")
            if is_excluded(board, title):
                print(f"[{board['key']}] 제외: {title}")
            else:
                embed = build_embed(board, article)
                if dry_run:
                    print(f"[{board['key']}] (DRY_RUN) 게시: {title}")
                else:
                    post_webhook(webhook, embed)
                    print(f"[{board['key']}] 게시: {title}")
                    time.sleep(1)
            seen.insert(0, article["id"])
            changed = True

        state[board["key"]] = seen[:KEEP_IDS]

    if changed:
        save_state(state)
    return 1 if failures == len(BOARDS) else 0


if __name__ == "__main__":
    sys.exit(main())
