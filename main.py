#!/usr/bin/env python3
"""
Premier League Goals Bot
Posts live Premier League goals to Telegram channels.

Data: API-Football (https://www.api-football.com / api-sports.io)
League ID 39 = English Premier League
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from typing import Any

import requests

# ==================== CONFIG ====================
FOOTBALL_API_KEY = os.getenv("FOOTBALL_API_KEY", "").strip()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHANNELS = [
    ch.strip()
    for ch in os.getenv("TELEGRAM_CHANNELS", "").split(",")
    if ch.strip()
]
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL", "45"))  # seconds
SEEN_FILE = os.getenv("SEEN_FILE", "seen_goals.json")
LEAGUE_ID = int(os.getenv("LEAGUE_ID", "39"))  # 39 = Premier League
SEASON = os.getenv("SEASON", "")  # e.g. 2025 — empty = auto
API_BASE = os.getenv("API_BASE", "https://v3.football.api-sports.io")
# ================================================


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M:%S UTC")


def load_seen() -> set[str]:
    if not os.path.exists(SEEN_FILE):
        return set()
    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return set(str(x) for x in data)
        if isinstance(data, dict):
            return set(str(x) for x in data.get("ids", []))
    except (OSError, json.JSONDecodeError, TypeError) as e:
        print(f"[{utc_now()}] Warning: could not load seen file: {e}")
    return set()


def save_seen(ids: set[str]) -> None:
    # Keep the last N ids to avoid unbounded growth
    ordered = list(ids)[-500:]
    try:
        with open(SEEN_FILE, "w", encoding="utf-8") as f:
            json.dump({"ids": ordered}, f)
    except OSError as e:
        print(f"[{utc_now()}] Warning: could not save seen file: {e}")


def current_season() -> int:
    if SEASON:
        return int(SEASON)
    # PL season year is the year the season starts (Aug)
    now = datetime.now(timezone.utc)
    return now.year if now.month >= 8 else now.year - 1


def api_get(path: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    headers = {
        "x-apisports-key": FOOTBALL_API_KEY,
    }
    url = f"{API_BASE.rstrip('/')}/{path.lstrip('/')}"
    try:
        r = requests.get(url, headers=headers, params=params or {}, timeout=25)
        r.raise_for_status()
        data = r.json()
        errors = data.get("errors")
        if errors:
            # API returns errors as dict or list depending on plan/status
            print(f"[{utc_now()}] API errors: {errors}")
            return None
        return data
    except requests.RequestException as e:
        print(f"[{utc_now()}] API request failed: {e}")
        return None


def fetch_live_fixtures() -> list[dict[str, Any]]:
    """Live PL fixtures only."""
    data = api_get(
        "fixtures",
        {
            "league": LEAGUE_ID,
            "season": current_season(),
            "live": "all",
        },
    )
    if not data:
        return []
    return data.get("response") or []


def fetch_fixture_events(fixture_id: int) -> list[dict[str, Any]]:
    data = api_get("fixtures/events", {"fixture": fixture_id})
    if not data:
        return []
    return data.get("response") or []


def goal_event_id(fixture_id: int, event: dict[str, Any]) -> str:
    """Stable id for a goal event."""
    time_info = event.get("time") or {}
    elapsed = time_info.get("elapsed")
    extra = time_info.get("extra")
    player = (event.get("player") or {}).get("id") or (event.get("player") or {}).get("name")
    team = (event.get("team") or {}).get("id") or (event.get("team") or {}).get("name")
    detail = event.get("detail") or ""
    return f"{fixture_id}:{elapsed}:{extra}:{player}:{team}:{detail}:{event.get('type')}"


def is_goal_event(event: dict[str, Any]) -> bool:
    if (event.get("type") or "").lower() != "goal":
        return False
    detail = (event.get("detail") or "").lower()
    # Skip missed penalties; count normal, penalty scored, own goal
    if "missed" in detail:
        return False
    return True


def format_minute(event: dict[str, Any]) -> str:
    t = event.get("time") or {}
    elapsed = t.get("elapsed")
    extra = t.get("extra")
    if elapsed is None:
        return "?"
    if extra:
        return f"{elapsed}+{extra}'"
    return f"{elapsed}'"


def format_goal_message(
    fixture: dict[str, Any],
    event: dict[str, Any],
) -> str:
    teams = fixture.get("teams") or {}
    home = (teams.get("home") or {}).get("name") or "Home"
    away = (teams.get("away") or {}).get("name") or "Away"
    goals = fixture.get("goals") or {}
    hs = goals.get("home")
    as_ = goals.get("away")
    score = f"{hs if hs is not None else '-'} - {as_ if as_ is not None else '-'}"

    team_name = (event.get("team") or {}).get("name") or "Unknown"
    player_name = (event.get("player") or {}).get("name") or "Unknown"
    assist_name = (event.get("assist") or {}).get("name")
    detail = event.get("detail") or "Normal Goal"
    minute = format_minute(event)

    emoji = "⚽"
    detail_l = detail.lower()
    if "penalty" in detail_l:
        emoji = "🎯"
    elif "own" in detail_l:
        emoji = "😱"

    lines = [
        f"{emoji} <b>GOAL!</b> · Premier League",
        "",
        f"<b>{home}</b> {score} <b>{away}</b>",
        f"⏱ {minute} · {team_name}",
        f"👤 {player_name}",
    ]
    if assist_name:
        lines.append(f"🅰️ Assist: {assist_name}")
    if detail and detail.lower() not in ("normal goal", "n/a"):
        lines.append(f"📌 {detail}")

    status = (fixture.get("fixture") or {}).get("status") or {}
    elapsed = status.get("elapsed")
    short = status.get("short") or ""
    if short:
        lines.append("")
        lines.append(f"Match: {short}" + (f" · {elapsed}'" if elapsed is not None else ""))

    return "\n".join(lines)


def telegram_post(method: str, payload: dict[str, Any], timeout: int = 20, retries: int = 2) -> tuple[bool, Any]:
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/{method}"
    last_error: Any = None
    for attempt in range(retries + 1):
        try:
            r = requests.post(url, json=payload, timeout=timeout)
            data = r.json() if r.content else {}
            if r.ok and data.get("ok"):
                return True, data
            last_error = data.get("description") or r.text
            if r.status_code == 429:
                retry_after = int(r.headers.get("Retry-After", 5))
                print(f"[{utc_now()}] Telegram rate limit, sleep {retry_after}s")
                time.sleep(retry_after)
                continue
            if 400 <= r.status_code < 500 and r.status_code != 429:
                break
        except requests.RequestException as e:
            last_error = str(e)
        if attempt < retries:
            time.sleep(1.5 * (attempt + 1))
    return False, last_error


def send_goal(text: str) -> None:
    for channel in TELEGRAM_CHANNELS:
        ok, result = telegram_post(
            "sendMessage",
            {
                "chat_id": channel,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
        )
        if ok:
            print(f"[{utc_now()}] ✅ Sent to {channel}")
        else:
            print(f"[{utc_now()}] ❌ Failed {channel}: {result}")


def process_live_matches(seen: set[str]) -> set[str]:
    fixtures = fetch_live_fixtures()
    if not fixtures:
        print(f"[{utc_now()}] No live PL matches")
        return seen

    print(f"[{utc_now()}] {len(fixtures)} live PL match(es)")

    for item in fixtures:
        fixture_meta = item.get("fixture") or {}
        fixture_id = fixture_meta.get("id")
        if not fixture_id:
            continue

        home = ((item.get("teams") or {}).get("home") or {}).get("name")
        away = ((item.get("teams") or {}).get("away") or {}).get("name")
        print(f"  → {home} vs {away} (id={fixture_id})")

        events = fetch_fixture_events(int(fixture_id))
        for event in events:
            if not is_goal_event(event):
                continue
            eid = goal_event_id(int(fixture_id), event)
            if eid in seen:
                continue

            msg = format_goal_message(item, event)
            print(f"[{utc_now()}] New goal: {eid}")
            send_goal(msg)
            seen.add(eid)
            save_seen(seen)
            time.sleep(1.0)

    return seen


def main() -> None:
    print("=" * 56)
    print("⚽ Premier League Goals Bot")
    print("=" * 56)
    print(f"League ID: {LEAGUE_ID} | Season: {current_season()}")
    print(f"Channels: {TELEGRAM_CHANNELS or '(none)'}")
    print(f"Poll every {CHECK_INTERVAL}s")
    print("=" * 56)

    if not FOOTBALL_API_KEY:
        print("❌ Missing FOOTBALL_API_KEY")
        return
    if not TELEGRAM_BOT_TOKEN:
        print("❌ Missing TELEGRAM_BOT_TOKEN")
        return
    if not TELEGRAM_CHANNELS:
        print("❌ Missing TELEGRAM_CHANNELS (comma-separated chat ids or @names)")
        return

    seen = load_seen()
    print(f"Loaded {len(seen)} previously seen goal event(s)")

    while True:
        try:
            seen = process_live_matches(seen)
        except Exception as e:
            print(f"[{utc_now()}] Error in main loop: {e}")
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
