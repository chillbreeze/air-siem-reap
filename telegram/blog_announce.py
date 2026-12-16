#!/usr/bin/env python3
"""
Announce new siemreap.cloud blog posts on the Telegram channel.

Looks at the Markdown posts in app/blog/ (read the same way app.py reads them)
and posts the title, summary and link of each finished post that hasn't been
announced yet. Announced posts are listed in blog_announced.txt, one per line.

A post is announced only when:
  - it has a title and a date, and no "draft: yes/true" line
  - the file hasn't changed for SETTLE_MINUTES (Obsidian saves as you type)
  - its page actually opens on the site

  python3 blog_announce.py          dry run: print what would be posted
  python3 blog_announce.py --send   post to the Telegram channel
  python3 blog_announce.py --mark-all-done
                                    record every current post as announced,
                                    without posting anything

Run by cron once a day at 8:00 am Phnom Penh time, so nobody gets an
alert at night. Exits with code 1 if anything failed.
"""

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

# --- Settings --------------------------------------------------------------

HERE = Path(__file__).resolve().parent
BLOG_DIR = HERE.parent / "app" / "blog"
TELEGRAM_ENV = HERE / "telegram.env"        # same bot and channel as the daily post
DONE_FILE = HERE / "blog_announced.txt"     # posts already announced

SITE = "https://siemreap.cloud"
SETTLE_MINUTES = 10     # wait until a post hasn't been saved for this long
TIMEOUT = 15            # seconds, for every network request

# --- Message wording (edit here, e.g. to add Khmer) ------------------------

TEMPLATE = """📝 New blog post: {title}
{summary}
{url}"""

# ---------------------------------------------------------------------------

log = logging.getLogger("blog_announce")


def load_env(path):
    """Read KEY=VALUE lines from an env file into a dict."""
    values = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def read_posts():
    """Finished posts in app/blog/, oldest first. Same rules as load_news() in app.py."""
    posts = []
    for path in BLOG_DIR.glob("*.md"):
        text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        header, _, _ = text.partition("\n\n")
        info = {}
        for line in header.splitlines():
            key, _, value = line.partition(":")
            info[key.strip().lower()] = value.strip()
        try:
            date = datetime.strptime(info.get("date", ""), "%Y-%m-%d")
        except ValueError:
            continue                        # the site skips it too
        if not info.get("title"):
            continue
        if info.get("draft", "").lower() in ("yes", "true"):
            continue
        posts.append({
            "slug": path.stem,
            "title": info["title"],
            "summary": info.get("summary", ""),
            "date": date,
            "age_minutes": (time.time() - path.stat().st_mtime) / 60,
        })
    posts.sort(key=lambda p: p["date"])
    return posts


def read_done():
    if not DONE_FILE.exists():
        return set()
    return {line.strip() for line in DONE_FILE.read_text().splitlines() if line.strip()}


def mark_done(slug):
    with DONE_FILE.open("a") as f:
        f.write(slug + "\n")


def page_is_live(url):
    try:
        return requests.get(url, timeout=TIMEOUT).status_code == 200
    except requests.RequestException as e:
        log.error("Could not open %s: %s", url, type(e).__name__)
        return False


def send_telegram(token, chat_id, text):
    """Post the message. Never logs the token or the URL (which contains it)."""
    try:
        # Link preview left on: it shows the post's title and summary
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            timeout=TIMEOUT,
        )
    except requests.RequestException as e:
        log.error("Telegram request failed: %s", type(e).__name__)
        return False

    try:
        body = resp.json()
    except ValueError:
        body = {}
    if resp.status_code == 200 and body.get("ok") is True:
        log.info("Posted to Telegram (message_id %s)", body.get("result", {}).get("message_id"))
        return True
    log.error("Telegram refused the post: HTTP %s, %s",
              resp.status_code, body.get("description", "no description"))
    return False


def main():
    parser = argparse.ArgumentParser(description="Announce new blog posts on Telegram")
    parser.add_argument("--send", action="store_true", help="post to Telegram (default: dry run)")
    parser.add_argument("--mark-all-done", action="store_true",
                        help="record all current posts as announced, without posting")
    args = parser.parse_args()

    logging.basicConfig(stream=sys.stdout, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")

    posts = read_posts()
    done = read_done()

    if args.mark_all_done:
        for p in posts:
            if p["slug"] not in done:
                mark_done(p["slug"])
                log.info("Marked as announced (not posted): %s", p["slug"])
        return 0

    new = [p for p in posts if p["slug"] not in done]
    if not new:
        return 0                            # nothing to do; stay quiet in the log

    if args.send:
        try:
            tg = load_env(TELEGRAM_ENV)
            token, chat_id = tg["TELEGRAM_BOT_TOKEN"], tg["TELEGRAM_CHAT_ID"]
        except (OSError, KeyError) as e:
            log.error("Could not read Telegram settings from %s: %s", TELEGRAM_ENV, type(e).__name__)
            return 1

    failed = False
    for p in new:
        if p["age_minutes"] < SETTLE_MINUTES:
            log.info("Waiting: %s was saved %.0f min ago", p["slug"], p["age_minutes"])
            continue

        url = f"{SITE}/blog/{p['slug']}/"
        if not page_is_live(url):
            log.error("Not announcing %s: page doesn't open yet", url)
            failed = True
            continue

        message = TEMPLATE.format(title=p["title"], summary=p["summary"], url=url).replace("\n\n", "\n")

        if not args.send:
            print(f"--- dry run, would post ---\n{message}")
            continue

        if send_telegram(token, chat_id, message):
            mark_done(p["slug"])
            log.info("Announced %s", p["slug"])
        else:
            failed = True                   # not marked done, so the next run tries again

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
