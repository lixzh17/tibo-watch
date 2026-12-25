#!/usr/bin/env python3
"""Watch an X/Twitter RSS feed for ChatGPT quota-reset announcements and push a notification.

Default target: @thsottiaux ("Tibo"). Zero dependencies (stdlib only).

Env vars (all optional except notification target):
  FEED_URLS           comma-separated RSS URLs
                      default: the public RSSHub mirror for @thsottiaux
  KEYWORD_RE          regex to match tweet text (default: reset|resetting|quota|rate limit|limit)
  STATE_FILE          path to seen-ids JSON (default: state.json next to this script)
  NOTIFY_ON_FIRST_RUN "1" to alert on existing tweets during first run (default 0: seed only)

  NTFY_URL            e.g. https://ntfy.sh/my-tibo-topic  (no account needed)
  TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID
  DISCORD_WEBHOOK_URL
"""

import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))

FEED_URLS = [
    u.strip()
    for u in (
        os.environ.get("FEED_URLS")
        or "https://rsshub.ktachibana.party/twitter/user/thsottiaux"
    ).split(",")
    if u.strip()
]
KEYWORD_RE = re.compile(
    os.environ.get("KEYWORD_RE", r"reset|resetting|quota|rate.?limit|limit|usage"),
    re.IGNORECASE,
)
STATE_FILE = os.environ.get("STATE_FILE") or os.path.join(HERE, "state.json")
NOTIFY_ON_FIRST_RUN = os.environ.get("NOTIFY_ON_FIRST_RUN", "0") == "1"
UA = "Mozilla/5.0 (tibo-watch/1.0)"
MAX_SEEN = 300


def log(msg):
    print(f"[{datetime.now(timezone.utc).isoformat(timespec='seconds')}] {msg}", flush=True)


def fetch(url, timeout=25, retries=2):
    last = None
    for _ in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
    raise last


def parse_feed(raw):
    root = ET.fromstring(raw)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        guid = (it.findtext("guid") or link).strip()
        date = (it.findtext("pubDate") or "").strip()
        items.append({"id": guid or link, "title": title, "link": link, "date": date})
    # Atom fallback (<entry>)
    if not items:
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for it in root.findall("a:entry", ns):
            link_el = it.find("a:link", ns)
            items.append(
                {
                    "id": (it.findtext("a:id", default="", namespaces=ns) or "").strip(),
                    "title": (it.findtext("a:title", default="", namespaces=ns) or "").strip(),
                    "link": link_el.get("href", "") if link_el is not None else "",
                    "date": (it.findtext("a:updated", default="", namespaces=ns) or "").strip(),
                }
            )
    return items


def notify(text, link):
    sent = False

    ntfy = os.environ.get("NTFY_URL", "").strip()
    if ntfy:
        try:
            req = urllib.request.Request(
                ntfy,
                data=(text + "\n" + link).encode("utf-8"),
                headers={
                    "Title": "Tibo: possible ChatGPT limit reset",
                    "Priority": "high",
                    "Tags": "rotating_light",
                    "Click": link,
                    "User-Agent": UA,
                },
                method="POST",
            )
            urllib.request.urlopen(req, timeout=20).read()
            sent = True
            log("notified via ntfy")
        except Exception as e:  # noqa: BLE001
            log(f"ntfy failed: {e}")

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if token and chat:
        try:
            msg = f"🚨 Tibo 可能发布了重置消息\n\n{text}\n{link}"
            url = f"https://api.telegram.org/bot{token}/sendMessage?" + urllib.parse.urlencode(
                {"chat_id": chat, "text": msg, "disable_web_page_preview": "false"}
            )
            urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=20).read()
            sent = True
            log("notified via telegram")
        except Exception as e:  # noqa: BLE001
            log(f"telegram failed: {e}")

    webhook = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if webhook:
        try:
            payload = json.dumps({"content": f"🚨 Tibo 可能发布了重置消息: {text}\n{link}"}).encode("utf-8")
            req = urllib.request.Request(
                webhook, data=payload, headers={"Content-Type": "application/json", "User-Agent": UA}, method="POST"
            )
            urllib.request.urlopen(req, timeout=20).read()
            sent = True
            log("notified via discord")
        except Exception as e:  # noqa: BLE001
            log(f"discord failed: {e}")

    return sent


def main():
    state = {}
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                state = json.load(f)
        except Exception as e:  # noqa: BLE001
            log(f"ignoring unreadable state file: {e}")

    ok_feeds = 0
    alerts = 0
    for feed in FEED_URLS:
        try:
            items = parse_feed(fetch(feed))
            ok_feeds += 1
        except Exception as e:  # noqa: BLE001
            log(f"feed failed {feed}: {e}")
            continue

        seen = state.get(feed, [])
        seen_set = set(seen)
        first_run = not seen

        new_items = [it for it in items if it["id"] and it["id"] not in seen_set]
        # Mark everything as seen regardless of keyword match (so we don't alert late)
        for it in items:
            if it["id"] and it["id"] not in seen_set:
                seen.append(it["id"])
        state[feed] = seen[-MAX_SEEN:]

        log(f"{feed}: {len(items)} items, {len(new_items)} new")
        for it in new_items:
            log(f"  [{it['date']}] {it['title'][:120]}")
            if first_run and not NOTIFY_ON_FIRST_RUN:
                continue
            if KEYWORD_RE.search(it["title"]):
                alerts += 1
                log(f"  MATCH -> {it['link']}")
                notify(it["title"], it["link"])

        if first_run and not NOTIFY_ON_FIRST_RUN:
            log("  first run: seeded state without notifying")

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)

    if ok_feeds == 0:
        log("no feed reachable")
        return 1
    log(f"done, {alerts} alert(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
