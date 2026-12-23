#!/usr/bin/env python3
"""
Premier League Goals Bot
Posts live Premier League goals to Telegram.

Providers (set PROVIDER env):
  kickoff         — KickoffAPI (default, faster live)
  footballdataio  — Footballdata.io
  apifootball     — API-Football / API-Sports (needs paid for current season)
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from typing import Any

import requests

# ==================== CONFIG ====================
PROVIDER = os.getenv("PROVIDER", "kickoff").strip().lower()

KICKOFF_API_KEY = os.getenv("KICKOFF_API_KEY", "").strip()
FOOTBALLDATAIO_API_KEY = os.getenv("FOOTBALLDATAIO_API_KEY", "").strip()
FOOTBALL_API_KEY = os.getenv("FOOTBALL_API_KEY", "").strip()  # API-Football

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHANNELS = [
    ch.strip()
    for ch in os.getenv("TELEGRAM_CHANNELS", "").split(",")
    if ch.strip()
]
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL", "60"))
SEEN_FILE = os.getenv("SEEN_FILE", "seen_goals.json")

# League ids differ by provider
# KickoffAPI / API-Football: 39 = Premier League
# Footballdata.io: 15 = Premier League
LEAGUE_ID = os.getenv("LEAGUE_ID", "").strip()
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
    ordered = list(ids)[-500:]
    try:
        with open(SEEN_FILE, "w", encoding="utf-8") as f:
            json.dump({"ids": ordered}, f)
    except OSError as e:
        print(f"[{utc_now()}] Warning: could not save seen file: {e}")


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


def format_goal_message(
    home: str,
    away: str,
    home_score: Any,
    away_score: Any,
    minute: str,
    team_name: str,
    player_name: str,
    assist_name: str | None = None,
    detail: str | None = None,
    status: str | None = None,
) -> str:
    score = f"{home_score if home_score is not None else '-'} - {away_score if away_score is not None else '-'}"
    emoji = "⚽"
    d = (detail or "").lower()
    if "penalty" in d:
        emoji = "🎯"
    elif "own" in d:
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
    if detail and detail.lower() not in ("normal goal", "n/a", "goal", ""):
        lines.append(f"📌 {detail}")
    if status:
        lines.append("")
        lines.append(f"Match: {status}")
    return "\n".join(lines)


# -------------------- KickoffAPI --------------------

def kickoff_get(path: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    url = f"https://api.kickoffapi.com{path}"
    try:
        r = requests.get(
            url,
            headers={"x-api-key": KICKOFF_API_KEY},
            params=params or {},
            timeout=25,
        )
        if r.status_code == 429:
            retry = int(r.headers.get("Retry-After", 60))
            print(f"[{utc_now()}] KickoffAPI rate limit, sleep {retry}s")
            time.sleep(retry)
            return None
        r.raise_for_status()
        return r.json()
    except requests.RequestException as e:
        print(f"[{utc_now()}] KickoffAPI error: {e}")
        return None


def process_kickoff(seen: set[str]) -> set[str]:
    league = LEAGUE_ID or "39"
    data = kickoff_get("/api/v2/fixtures", {"live": "all", "league": league, "limit": 50})
    if not data:
        print(f"[{utc_now()}] No KickoffAPI response")
        return seen

    fixtures = data.get("data") or []
    if not fixtures:
        print(f"[{utc_now()}] No live PL matches (KickoffAPI)")
        return seen

    print(f"[{utc_now()}] {len(fixtures)} live match(es) via KickoffAPI")

    for fx in fixtures:
        fid = fx.get("id")
        if not fid:
            continue
        home = (fx.get("home") or {}).get("name") or "Home"
        away = (fx.get("away") or {}).get("name") or "Away"
        score = fx.get("score") or {}
        hs, aws = score.get("home"), score.get("away")
        status = (fx.get("status") or {}).get("short") or ""
        elapsed = (fx.get("status") or {}).get("elapsed")
        status_line = f"{status}" + (f" · {elapsed}'" if elapsed is not None else "")

        print(f"  → {home} vs {away} ({fid})")

        events_data = kickoff_get(f"/api/v2/fixtures/{fid}/events")
        events = (events_data or {}).get("data") or []

        for ev in events:
            etype = (ev.get("type") or "").lower()
            if etype not in ("goal",):
                continue
            detail = ev.get("detail") or ""
            if "missed" in detail.lower():
                continue

            t = ev.get("time") or {}
            elapsed_m = t.get("elapsed")
            extra = t.get("extra")
            minute = f"{elapsed_m}+{extra}'" if extra else f"{elapsed_m}'" if elapsed_m is not None else "?"

            team_name = (ev.get("team") or {}).get("name") or "Unknown"
            player_name = (ev.get("player") or {}).get("name") or "Unknown"
            assist_name = (ev.get("assist") or {}).get("name")

            eid = f"kickoff:{fid}:{elapsed_m}:{extra}:{player_name}:{team_name}:{detail}"
            if eid in seen:
                continue

            msg = format_goal_message(
                home, away, hs, aws, minute, team_name, player_name, assist_name, detail, status_line
            )
            print(f"[{utc_now()}] New goal: {eid}")
            send_goal(msg)
            seen.add(eid)
            save_seen(seen)
            time.sleep(1.0)

    return seen


# -------------------- Footballdata.io --------------------

def fdio_get(path: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    url = f"https://footballdata.io/api/v1{path}"
    try:
        r = requests.get(
            url,
            headers={"Authorization": f"Bearer {FOOTBALLDATAIO_API_KEY}"},
            params=params or {},
            timeout=25,
        )
        r.raise_for_status()
        return r.json()
    except requests.RequestException as e:
        print(f"[{utc_now()}] Footballdata.io error: {e}")
        return None


def process_footballdataio(seen: set[str]) -> set[str]:
    # PL league_id on this provider is 15
    league = LEAGUE_ID or "15"
    data = fdio_get("/fixtures/live", {"league_id": league})
    if not data:
        # try without league filter
        data = fdio_get("/fixtures/live")
    if not data:
        print(f"[{utc_now()}] No Footballdata.io response")
        return seen

    # Response shapes vary: data may be list or {data: [...]}
    raw = data.get("data") if isinstance(data, dict) else data
    if isinstance(raw, dict):
        fixtures = raw.get("fixtures") or raw.get("matches") or []
    elif isinstance(raw, list):
        fixtures = raw
    else:
        fixtures = []

    # Filter to Premier League if possible
    pl_fixtures = []
    for fx in fixtures:
        lg = fx.get("league") or fx.get("competition") or {}
        lg_id = str(lg.get("id") or lg.get("league_id") or fx.get("league_id") or "")
        lg_name = (lg.get("name") or "").lower()
        if lg_id in ("15", league) or "premier" in lg_name:
            pl_fixtures.append(fx)
        elif not league:
            pl_fixtures.append(fx)

    if not pl_fixtures and fixtures:
        # If filter empty but we have live games, use all (user can restrict)
        pl_fixtures = fixtures

    if not pl_fixtures:
        print(f"[{utc_now()}] No live PL matches (Footballdata.io)")
        return seen

    print(f"[{utc_now()}] {len(pl_fixtures)} live match(es) via Footballdata.io")

    for fx in pl_fixtures:
        fid = fx.get("id") or fx.get("match_id") or fx.get("fixture_id")
        if not fid:
            continue

        home_obj = fx.get("home") or fx.get("home_team") or (fx.get("teams") or {}).get("home") or {}
        away_obj = fx.get("away") or fx.get("away_team") or (fx.get("teams") or {}).get("away") or {}
        home = home_obj.get("name") if isinstance(home_obj, dict) else str(home_obj or "Home")
        away = away_obj.get("name") if isinstance(away_obj, dict) else str(away_obj or "Away")

        score = fx.get("score") or fx.get("goals") or {}
        if isinstance(score, dict):
            hs = score.get("home") or score.get("fulltime", {}).get("home") if isinstance(score.get("fulltime"), dict) else score.get("home")
            aws = score.get("away") or score.get("fulltime", {}).get("away") if isinstance(score.get("fulltime"), dict) else score.get("away")
        else:
            hs, aws = fx.get("home_score"), fx.get("away_score")

        status = fx.get("status") or fx.get("minute") or ""
        if isinstance(status, dict):
            status = status.get("short") or status.get("long") or ""

        print(f"  → {home} vs {away} ({fid})")

        events_data = fdio_get(f"/matches/{fid}/events")
        if not events_data:
            events_data = fdio_get(f"/matches/{fid}")

        events = []
        if isinstance(events_data, dict):
            inner = events_data.get("data") or events_data
            if isinstance(inner, dict):
                events = inner.get("events") or inner.get("goals") or []
            elif isinstance(inner, list):
                events = inner

        for ev in events:
            etype = (ev.get("type") or ev.get("event_type") or "").lower()
            if "goal" not in etype and etype not in ("g", "goal"):
                # some APIs mark goals differently
                if not ev.get("player") and not ev.get("scorer"):
                    continue
                if etype and "card" in etype:
                    continue

            detail = ev.get("detail") or ev.get("description") or "Goal"
            if "missed" in str(detail).lower():
                continue

            minute_raw = ev.get("minute") or ev.get("time") or ev.get("elapsed")
            if isinstance(minute_raw, dict):
                elapsed_m = minute_raw.get("elapsed")
                extra = minute_raw.get("extra")
                minute = f"{elapsed_m}+{extra}'" if extra else f"{elapsed_m}'" if elapsed_m is not None else "?"
            else:
                minute = f"{minute_raw}'" if minute_raw is not None else "?"

            team_name = (
                (ev.get("team") or {}).get("name")
                if isinstance(ev.get("team"), dict)
                else ev.get("team_name") or ev.get("team") or "Unknown"
            )
            player_name = (
                (ev.get("player") or {}).get("name")
                if isinstance(ev.get("player"), dict)
                else ev.get("player_name") or ev.get("scorer") or "Unknown"
            )
            assist = ev.get("assist") or {}
            assist_name = assist.get("name") if isinstance(assist, dict) else ev.get("assist_name")

            eid = f"fdio:{fid}:{minute}:{player_name}:{team_name}:{detail}"
            if eid in seen:
                continue

            msg = format_goal_message(
                home, away, hs, aws, minute, str(team_name), str(player_name), assist_name, str(detail), str(status)
            )
            print(f"[{utc_now()}] New goal: {eid}")
            send_goal(msg)
            seen.add(eid)
            save_seen(seen)
            time.sleep(1.0)

    return seen


# -------------------- API-Football (legacy) --------------------

def apifootball_get(path: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    try:
        r = requests.get(
            f"https://v3.football.api-sports.io/{path.lstrip('/')}",
            headers={"x-apisports-key": FOOTBALL_API_KEY},
            params=params or {},
            timeout=25,
        )
        r.raise_for_status()
        data = r.json()
        if data.get("errors"):
            print(f"[{utc_now()}] API-Football errors: {data.get('errors')}")
            return None
        return data
    except requests.RequestException as e:
        print(f"[{utc_now()}] API-Football error: {e}")
        return None


def process_apifootball(seen: set[str]) -> set[str]:
    from datetime import datetime as dt

    now = dt.now(timezone.utc)
    season = now.year if now.month >= 8 else now.year - 1
    league = LEAGUE_ID or "39"

    data = apifootball_get("fixtures", {"league": league, "season": season, "live": "all"})
    if not data:
        return seen
    fixtures = data.get("response") or []
    if not fixtures:
        print(f"[{utc_now()}] No live PL matches (API-Football)")
        return seen

    print(f"[{utc_now()}] {len(fixtures)} live match(es) via API-Football")
    for item in fixtures:
        fid = (item.get("fixture") or {}).get("id")
        if not fid:
            continue
        teams = item.get("teams") or {}
        home = (teams.get("home") or {}).get("name") or "Home"
        away = (teams.get("away") or {}).get("name") or "Away"
        goals = item.get("goals") or {}
        hs, aws = goals.get("home"), goals.get("away")
        st = (item.get("fixture") or {}).get("status") or {}
        status_line = f"{st.get('short') or ''}" + (f" · {st.get('elapsed')}'" if st.get("elapsed") is not None else "")

        events_data = apifootball_get("fixtures/events", {"fixture": fid})
        events = (events_data or {}).get("response") or []
        for ev in events:
            if (ev.get("type") or "").lower() != "goal":
                continue
            detail = ev.get("detail") or ""
            if "missed" in detail.lower():
                continue
            t = ev.get("time") or {}
            elapsed_m, extra = t.get("elapsed"), t.get("extra")
            minute = f"{elapsed_m}+{extra}'" if extra else f"{elapsed_m}'" if elapsed_m is not None else "?"
            team_name = (ev.get("team") or {}).get("name") or "Unknown"
            player_name = (ev.get("player") or {}).get("name") or "Unknown"
            assist_name = (ev.get("assist") or {}).get("name")
            eid = f"apifb:{fid}:{elapsed_m}:{extra}:{player_name}:{team_name}:{detail}"
            if eid in seen:
                continue
            msg = format_goal_message(home, away, hs, aws, minute, team_name, player_name, assist_name, detail, status_line)
            print(f"[{utc_now()}] New goal: {eid}")
            send_goal(msg)
            seen.add(eid)
            save_seen(seen)
            time.sleep(1.0)
    return seen


def main() -> None:
    print("=" * 56)
    print("⚽ Premier League Goals Bot")
    print(f"Provider: {PROVIDER}")
    print("=" * 56)
    print(f"Channels: {TELEGRAM_CHANNELS or '(none)'}")
    print(f"Poll every {CHECK_INTERVAL}s")
    print("=" * 56)

    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHANNELS:
        print("❌ Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHANNELS")
        return

    if PROVIDER == "kickoff":
        if not KICKOFF_API_KEY:
            print("❌ Set KICKOFF_API_KEY (get free key at https://kickoffapi.com)")
            return
        worker = process_kickoff
    elif PROVIDER in ("footballdataio", "fdio", "footballdata"):
        if not FOOTBALLDATAIO_API_KEY:
            print("❌ Set FOOTBALLDATAIO_API_KEY (https://footballdata.io)")
            return
        worker = process_footballdataio
    elif PROVIDER in ("apifootball", "api-football", "apisports"):
        if not FOOTBALL_API_KEY:
            print("❌ Set FOOTBALL_API_KEY")
            return
        worker = process_apifootball
    else:
        print(f"❌ Unknown PROVIDER={PROVIDER}. Use: kickoff | footballdataio | apifootball")
        return

    seen = load_seen()
    print(f"Loaded {len(seen)} previously seen goal event(s)")

    while True:
        try:
            seen = worker(seen)
        except Exception as e:
            print(f"[{utc_now()}] Error in main loop: {e}")
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
