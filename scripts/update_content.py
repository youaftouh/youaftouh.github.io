#!/usr/bin/env python3
"""
Update script for Yasser Ouaftouh's personal website.
Fetches the latest:
  1. YouTube drone videos from @eirefly (via RSS with direct channel fallback)
  2. Chess.com blog posts from yasser-blog via Chess.com member activity API
     (with newest-first sorting and preservation of previously fetched posts)
and updates the corresponding YAML files in _data/.

Run anytime with:
    python3 scripts/update_content.py
"""

import argparse
import os
import re
import json
import datetime
import time
from itertools import count
import urllib.request
from urllib.error import HTTPError
import xml.etree.ElementTree as ET

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "_data")
DRONE_FILE = os.path.join(DATA_DIR, "drone_videos.yml")
CHESS_FILE = os.path.join(DATA_DIR, "chess_blogs.yml")

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9"
}
API_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "X-Requested-With": "XMLHttpRequest"
}

KNOWN_DRONE_LOCATIONS = {
    "iMlPiBvgdKE": "Co. Wexford, Ireland",
    "b7JBlVZCg8w": "Nador, Morocco",
    "HaqDH3Xhlmk": "Cologne, Germany",
    "kEUDAkEFlDI": "Co. Wicklow, Ireland",
    "6UgYkR3rRdk": "Łochów, Poland",
    "2OM9ucFEG2E": "Nador, Morocco",
    "TCStNOvfqFg": "Dublin, Ireland",
    "8RN9peu5Y2k": "Dublin, Ireland",
    "VEHnEv2_DXo": "Dublin, Ireland",
    "YkI4yjkr1Q8": "Dublin, Ireland",
    "mAT62iYsP9I": "Cologne, Germany",
}

MONTH_NAMES = ["January", "February", "March", "April", "May", "June",
               "July", "August", "September", "October", "November", "December"]


def infer_location(title, vid_id=""):
    if vid_id in KNOWN_DRONE_LOCATIONS:
        return KNOWN_DRONE_LOCATIONS[vid_id]
    if any(k in title for k in ["IE", "Ireland", "Wexford", "Wicklow", "Dublin", "Park", "Cliff"]):
        return "Ireland"
    if any(k in title for k in ["Cologne", "Germany", "Rhein"]):
        return "Germany"
    if any(k in title for k in ["Nador", "Morocco", "الناظور"]):
        return "Morocco"
    if "Poland" in title:
        return "Poland"
    return "Aerial Film"


def channel_video_pairs(html):
    """Read each ID and title from the same YouTube card, never across cards."""
    match = re.search(r"(?:var\s+)?ytInitialData\s*=\s*", html)
    if not match:
        return []
    data, _ = json.JSONDecoder().raw_decode(html[match.end():])
    pairs = []
    seen = set()

    def walk(node):
        if isinstance(node, list):
            for child in node:
                walk(child)
        elif isinstance(node, dict):
            card = node.get("lockupViewModel")
            legacy = node.get("videoRenderer")
            if card:
                video_id = card.get("contentId", "")
                title = card.get("metadata", {}).get("lockupMetadataViewModel", {}).get("title", {}).get("content", "")
            elif legacy:
                video_id = legacy.get("videoId", "")
                title = "".join(run.get("text", "") for run in legacy.get("title", {}).get("runs", []))
            else:
                for child in node.values():
                    walk(child)
                return
            if re.fullmatch(r"[a-zA-Z0-9_-]{11}", video_id) and title and video_id not in seen:
                seen.add(video_id)
                pairs.append((video_id, title))

    walk(data)
    return pairs


def update_drone_videos():
    print("-> Fetching latest drone videos from @eirefly...")
    channel_id = "UCMkm8dHQ2chmNv6m4NP9rvA"
    feed_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"

    videos = []
    feed_success = False

    # 1. Try YouTube RSS feed
    try:
        req = urllib.request.Request(feed_url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=12) as resp:
            xml_data = resp.read()
            root = ET.fromstring(xml_data)
            ns = {
                "atom": "http://www.w3.org/2005/Atom",
                "yt": "http://www.youtube.com/xml/schemas/2015",
                "media": "http://search.yahoo.com/mrss/",
            }
            entries = root.findall("atom:entry", ns)
            if entries:
                for entry in entries:
                    vid_id = entry.find("yt:videoId", ns).text
                    title = entry.find("atom:title", ns).text
                    published = entry.find("atom:published", ns).text
                    media_group = entry.find("media:group", ns)
                    thumb = f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"
                    if media_group is not None:
                        thumb_elem = media_group.find("media:thumbnail", ns)
                        if thumb_elem is not None and "url" in thumb_elem.attrib:
                            thumb = thumb_elem.attrib["url"]

                    date_str = published
                    try:
                        parts = published.split("T")[0].split("-")
                        year = parts[0]
                        month = MONTH_NAMES[int(parts[1]) - 1]
                        date_str = f"{month} {year}"
                    except Exception:
                        pass

                    videos.append({
                        "id": vid_id,
                        "title": title,
                        "thumbnail": thumb,
                        "youtube_url": f"https://www.youtube.com/watch?v={vid_id}",
                        "location": infer_location(title, vid_id),
                        "date": date_str
                    })
                feed_success = True
                print(f"✓ Retrieved {len(videos)} videos from RSS feed.")
    except Exception as e:
        print(f"Notice: RSS feed retrieval returned: {e}")

    # 2. Fallback: scrape directly from channel page if RSS failed or was empty
    if not feed_success or not videos:
        print("-> Using fallback: scraping @eirefly channel page directly...")
        try:
            chan_url = "https://www.youtube.com/@eirefly/videos"
            req = urllib.request.Request(chan_url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=12) as resp:
                html = resp.read().decode('utf-8', errors='ignore')
                matches = channel_video_pairs(html)
                seen_ids = set()
                for vid_id, title in matches:
                    if vid_id not in seen_ids:
                        seen_ids.add(vid_id)
                        clean_title = title
                        videos.append({
                            "id": vid_id,
                            "title": clean_title,
                            "thumbnail": f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg",
                            "youtube_url": f"https://www.youtube.com/watch?v={vid_id}",
                            "location": infer_location(clean_title, vid_id),
                            "date": "Aerial Film"
                        })
                if videos:
                    print(f"✓ Scraped {len(videos)} videos from channel page.")
        except Exception as e:
            print(f"Notice: Direct channel scrape failed: {e}")

    if videos:
        yaml_lines = ["# Drone videos from @eirefly YouTube channel (https://www.youtube.com/@eirefly/videos)"]
        for v in videos:
            clean_title = v["title"].replace('"', '\\"')
            yaml_lines.append(f'- id: "{v["id"]}"')
            yaml_lines.append(f'  title: "{clean_title}"')
            yaml_lines.append(f'  thumbnail: "{v["thumbnail"]}"')
            yaml_lines.append(f'  youtube_url: "{v["youtube_url"]}"')
            yaml_lines.append(f'  location: "{v["location"]}"')
            yaml_lines.append(f'  date: "{v["date"]}"')
            yaml_lines.append("")

        with open(DRONE_FILE, "w", encoding="utf-8") as f:
            f.write("\n".join(yaml_lines).strip() + "\n")
        print(f"✓ Updated {DRONE_FILE} with {len(videos)} videos.")
    else:
        print(f"Kept existing {DRONE_FILE} (no new video updates retrieved).")


def clean_text(text):
    if not text:
        return ""
    text = text.replace("&quot;", '"').replace("&#039;", "'").replace("&#39;", "'").replace("&amp;", "&")
    text = text.replace("&nbsp;", " ").replace("\u00a0", " ")
    text = re.sub(r'\s+', ' ', text).strip()
    return text


class ChessActivityForbidden(RuntimeError):
    pass


def fetch_activity_page(page):
    endpoint = "https://www.chess.com/callback/member/activity/yasseruski"
    fresh = time.time_ns()
    cached_items = []
    last_error = None
    attempt = 0
    forbidden_retries = 0
    max_forbidden_retries = 5
    forbidden_retry_interval = 60
    while attempt < 3:
        # Try fresh cache entries before falling back to the regular profile URL.
        query = f"page={page}"
        if attempt < 2:
            query += f"&fresh={fresh}-{attempt}"
        req = urllib.request.Request(f"{endpoint}?{query}", headers=API_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.load(resp)
            items = data.get("recentContents")
            if not isinstance(items, list):
                raise ValueError("invalid recentContents")
            if not data.get("expired") and (items or page > 1):
                return items
            if items and not cached_items:
                cached_items = items
            last_error = "expired activity" if data.get("expired") else "empty first page"
        except HTTPError as error:
            if error.code == 403:
                if forbidden_retries == max_forbidden_retries:
                    raise ChessActivityForbidden(
                        f"Unable to refresh Chess.com activity on page {page}: {error}"
                    ) from error
                forbidden_retries += 1
                error.close()
                print(
                    f"Chess.com returned HTTP 403 on page {page}. "
                    f"Retrying in {forbidden_retry_interval}s "
                    f"({forbidden_retries}/{max_forbidden_retries}).",
                    flush=True,
                )
                time.sleep(forbidden_retry_interval)
                continue
            last_error = str(error)
        except (OSError, ValueError, AttributeError) as error:
            last_error = str(error)
        attempt += 1
        if attempt < 3:
            time.sleep(2 ** (attempt - 1))

    # Chess.com's profile also displays populated expired activity responses.
    # An empty expired response cannot establish the end of pagination.
    if cached_items:
        print(f"::warning::Using cached Chess.com activity on page {page}")
        return cached_items
    raise RuntimeError(f"Unable to refresh Chess.com activity on page {page}: {last_error}")


def fetch_chess_blogs():
    blog_url = "https://www.chess.com/blog/"
    posts = {}
    seen_pages = set()
    for page in count(1):
        items = fetch_activity_page(page)
        if not items:
            break
        page_ids = tuple(item["id"] for item in items)
        if page_ids in seen_pages:
            raise RuntimeError(f"Chess.com repeated an activity page on page {page}")
        seen_pages.add(page_ids)

        for item in items:
            if item.get("type") != "blog":
                continue
            path = (item.get("url") or "").removeprefix(blog_url)
            path = path.removeprefix("/blog/")
            if not re.fullmatch(r"yasser-blog/[\w-]+", path):
                continue
            url = blog_url + path
            excerpt = clean_text(item.get("body"))
            posts[url] = {
                "title": clean_text(item.get("title")) or "Chess Blog Post",
                "url": url,
                "thumbnail": item.get("image") or "",
                "date": item.get("localized_date") or "Chess.com Blog",
                "excerpt": excerpt[:277] + "..." if len(excerpt) > 280 else excerpt,
            }
    if not posts:
        raise RuntimeError("Chess.com returned no posts for yasser-blog")
    return posts


def chess_blog_date(post):
    try:
        return datetime.datetime.strptime(post["date"], "%b %d, %Y").date()
    except ValueError:
        return datetime.date.min


def update_chess_blogs(*, keep_saved_chess_on_403=False):
    print("-> Fetching Chess.com blogs from yasser-blog...")

    existing = {}
    if os.path.exists(CHESS_FILE):
        with open(CHESS_FILE, encoding="utf-8") as f:
            for block in f.read().split("\n- title: ")[1:]:
                fields = dict(re.findall(r'^(?:  )?(\w+): (".*")$', "title: " + block, re.M))
                entry = {key: json.loads(value) for key, value in fields.items()}
                existing[entry["url"]] = entry

    try:
        posts = fetch_chess_blogs()
    except ChessActivityForbidden as error:
        if not keep_saved_chess_on_403 or not existing:
            raise
        print(f"::warning::{error}. Keeping the saved chess posts.")
        return
    print(f"✓ Retrieved {len(posts)} posts from Chess.com activity.")

    for url, p in posts.items():
        if not p["thumbnail"]:
            p["thumbnail"] = existing.get(url, {}).get("thumbnail", "")
        if not p["thumbnail"]:
            try:
                req = urllib.request.Request(p["url"], headers=HEADERS)
                with urllib.request.urlopen(req, timeout=8) as resp:
                    html = resp.read().decode("utf-8", errors="ignore")
                    img = re.search(r'<meta property="og:image" content="([^"]+)"', html)
                    if img:
                        p["thumbnail"] = img.group(1)
            except Exception as e:
                print(f"Notice: fetching og:image for {p['url']}: {e}")

    posts = sorted((existing | posts).values(), key=chess_blog_date, reverse=True)
    yaml_lines = ["# Chess.com blogs by Yasser (yasser-blog / yasseruski)"]
    for post in posts:
        for key in ("title", "url", "thumbnail", "date", "excerpt"):
            prefix = "- " if key == "title" else "  "
            yaml_lines.append(f"{prefix}{key}: {json.dumps(post[key], ensure_ascii=False)}")
        yaml_lines.append("")

    with open(CHESS_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(yaml_lines).rstrip() + "\n")
    print(f"✓ Updated {CHESS_FILE} with {len(posts)} posts (newest first).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Refresh the website's content data.")
    parser.add_argument("source", nargs="?", choices=("drone", "chess", "all"), default="all")
    parser.add_argument("--keep-saved-chess-on-403", action="store_true",
                        help="Keep saved chess posts and warn if Chess.com denies access.")
    args = parser.parse_args()
    if args.source in ("drone", "all"):
        update_drone_videos()
    if args.source in ("chess", "all"):
        update_chess_blogs(keep_saved_chess_on_403=args.keep_saved_chess_on_403)
    print("Done!")
