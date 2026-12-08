#!/usr/bin/env python3
"""
Instagram リール自動投稿スクリプト（船橋パレタ用）

posts.json の中から「公開時刻を過ぎていて、まだ投稿していない」リールを1本選び、
Instagram Graph API（Instagram ログイン版）で投稿します。
投稿に成功すると posts.json にメディアIDと投稿日時を書き込みます。

必要な環境変数:
  IG_USER_ID       17841418388621218
  IG_ACCESS_TOKEN  EAAZAgriBuA6kBTJwfDgryNUb7iFldCcOWkDa1YGtZAGDWF369tIqtt1u6rUy9bMrFcB3qxozpOAZCW8W9sv6zuyzCujexuZAXQGN2j72fkDLXhGZCet6nhS8Ncgf9bIzyGdZBXjK12CzU8pUilLOZC5x1FwWfR4fdFXBRSWegeZAWT4Lnvlzhnput9Pj48Q2VWZC5AaSZBO59S8ZAeYPnOZAy0TFywZBjUddPtLt4I9hd57P1MOQbHqv9ZAUSRpQZDZD
  VIDEO_BASE_URL   https://make-a-information-site.github.io/soccer-teamsite/
任意:
  GRAPH_API_VERSION  既定 v25.0
  DRY_RUN=1          実際には投稿せず、何をするかだけ表示

標準ライブラリだけで動きます（pip install 不要）。
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

JST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parent
POSTS_FILE = ROOT / "posts.json"

API_VERSION = os.environ.get("GRAPH_API_VERSION", "v25.0")
API_HOST = f"https://graph.instagram.com/{API_VERSION}"

POLL_INTERVAL_SEC = 10
POLL_TIMEOUT_SEC = 15 * 60  # 動画処理を最大15分待つ
MAX_POSTS_PER_RUN = 1       # 1回の実行で投稿する本数（連投を避ける）


def log(msg: str) -> None:
    print(f"[{datetime.now(JST):%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def env(name: str, required: bool = True) -> str:
    value = os.environ.get(name, "").strip()
    if required and not value:
        sys.exit(f"環境変数 {name} が設定されていません")
    return value


# ---------- API 呼び出し ----------

def api(method: str, path: str, token: str, params: dict | None = None) -> dict:
    url = f"{API_HOST}/{path.lstrip('/')}"
    headers = {"Authorization": f"Bearer {token}"}
    data = None
    if method == "GET" and params:
        url += "?" + urllib.parse.urlencode(params)
    elif params:
        data = json.dumps(params).encode()
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            return json.loads(res.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise RuntimeError(f"API エラー {e.code} ({method} {path}): {body}") from None


def check_video_reachable(url: str) -> None:
    """Instagram が取りに行けるか、先に自分で確かめる"""
    req = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            ctype = res.headers.get("Content-Type", "")
            if "video" not in ctype and "octet-stream" not in ctype:
                log(f"注意: Content-Type が動画ではありません ({ctype})")
    except urllib.error.HTTPError as e:
        raise RuntimeError(
            f"動画URLにアクセスできません ({e.code}): {url}\n"
            "GitHub Pages への反映前の可能性があります。数分後に再実行してください。"
        ) from None


def create_container(user_id, token, video_url, caption, cover_url=None) -> str:
    params = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "share_to_feed": True,  # フィードにも表示
    }
    if cover_url:
        params["cover_url"] = cover_url
    res = api("POST", f"{user_id}/media", token, params)
    return res["id"]


def wait_until_ready(container_id, token) -> None:
    deadline = time.time() + POLL_TIMEOUT_SEC
    while time.time() < deadline:
        res = api("GET", container_id, token, {"fields": "status_code,status"})
        code = res.get("status_code")
        log(f"  処理状況: {code}")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"動画処理に失敗しました: {res}")
        time.sleep(POLL_INTERVAL_SEC)
    raise RuntimeError("動画処理がタイムアウトしました")


def publish(user_id, token, container_id) -> str:
    res = api("POST", f"{user_id}/media_publish", token, {"creation_id": container_id})
    return res["id"]


def get_permalink(media_id, token) -> str:
    try:
        return api("GET", media_id, token, {"fields": "permalink"}).get("permalink", "")
    except RuntimeError:
        return ""


def check_quota(user_id, token) -> None:
    try:
        res = api("GET", f"{user_id}/content_publishing_limit", token,
                  {"fields": "quota_usage,config"})
        item = (res.get("data") or [{}])[0]
        log(f"24時間の投稿数: {item.get('quota_usage')} / {item.get('config', {}).get('quota_total')}")
    except RuntimeError as e:
        log(f"投稿上限の確認はスキップ: {e}")


# ---------- キュー処理 ----------

def load_posts() -> list[dict]:
    return json.loads(POSTS_FILE.read_text(encoding="utf-8"))


def save_posts(posts: list[dict]) -> None:
    POSTS_FILE.write_text(json.dumps(posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def due_posts(posts: list[dict], now: datetime) -> list[dict]:
    due = []
    for p in posts:
        if p.get("posted_at") or p.get("skip"):
            continue
        publish_at = datetime.fromisoformat(p["publish_at"])
        if publish_at.tzinfo is None:
            publish_at = publish_at.replace(tzinfo=JST)
        if publish_at <= now:
            due.append(p)
    return sorted(due, key=lambda p: p["publish_at"])


def to_url(base: str, path_or_url: str) -> str:
    if path_or_url.startswith("http"):
        return path_or_url
    return base.rstrip("/") + "/" + path_or_url.lstrip("/")


def main() -> int:
    dry_run = os.environ.get("DRY_RUN") == "1"
    user_id = env("17841418388621218", required=not dry_run)
    token = env("EAAZAgriBuA6kBTLUH0wJ6DN6PoP4AvwHWtJkqBKgD4l7d6ZCZBH7LhIDqorfVcisF2VPRUC923rbfynCoNeozYVv7d94PW8UjqUOiyvZB8g329atEUejAW7Ph6UTonvaxqXxtHGZBLA7eypR2QXqVOpjfebSD88sdxMqkYJnkY3Nu7vAGBX69w5qo59qqJLBdlamu5x0YDBn3QC3Iydn2vyw3QuZAtGFpALMs3TlYrxZC0clL7eqtnLMQZDZD", required=not dry_run)
    base = env("https://make-a-information-site.github.io/soccer-teamsite/")

    posts = load_posts()
    targets = due_posts(posts, datetime.now(JST))[:MAX_POSTS_PER_RUN]
    if not targets:
        log("投稿予定のリールはありません")
        return 0

    if not dry_run:
        check_quota(user_id, token)

    failed = False
    for p in targets:
        video_url = to_url(base, p["video"])
        cover_url = to_url(base, p["cover"]) if p.get("cover") else None
        log(f"投稿: {p['id']}  {video_url}")

        if dry_run:
            log("  DRY_RUN のため投稿しません")
            log("  キャプション:\n" + p["caption"])
            continue

        try:
            check_video_reachable(video_url)
            container_id = create_container(user_id, token, video_url, p["caption"], cover_url)
            log(f"  コンテナ作成: {container_id}")
            wait_until_ready(container_id, token)
            media_id = publish(user_id, token, container_id)
            p["media_id"] = media_id
            p["permalink"] = get_permalink(media_id, token)
            p["posted_at"] = datetime.now(JST).isoformat(timespec="seconds")
            p.pop("last_error", None)
            log(f"  公開しました: {p['permalink'] or media_id}")
        except Exception as e:  # 1本失敗しても記録して次回に回す
            failed = True
            p["last_error"] = f"{datetime.now(JST):%Y-%m-%d %H:%M} {e}"[:500]
            log(f"  失敗: {e}")

        save_posts(posts)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
