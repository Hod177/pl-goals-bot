# pl-goals-bot

Telegram bot that posts **Premier League goals in real time**.

It polls [API-Football](https://www.api-football.com) for live PL fixtures, reads match events, and sends a formatted goal alert to your Telegram channel(s).

## Example message

```
⚽ GOAL! · Premier League

Arsenal 2 - 1 Chelsea
⏱ 67' · Arsenal
👤 Bukayo Saka
🅰️ Assist: Martin Ødegaard
📌 Normal Goal

Match: 2H · 67'
```

Own goals and penalties use different emojis (`😱` / `🎯`).

## Setup

### 1. API-Football key
1. Sign up at [dashboard.api-football.com](https://dashboard.api-football.com) (or API-Sports)
2. Copy your API key  
Free tier is enough to test (~100 requests/day). For match days, a paid plan is recommended so you can poll often.

### 2. Telegram bot
1. Message [@BotFather](https://t.me/BotFather) → `/newbot`
2. Copy the bot token
3. Add the bot as **admin** to your channel(s), or start a private chat and get your chat id via [@userinfobot](https://t.me/userinfobot)

### 3. Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `FOOTBALL_API_KEY` | yes | API-Football / API-Sports key |
| `TELEGRAM_BOT_TOKEN` | yes | Bot token from BotFather |
| `TELEGRAM_CHANNELS` | yes | Comma-separated `@channel` or numeric chat ids |
| `CHECK_INTERVAL` | no | Seconds between polls (default `45`) |
| `LEAGUE_ID` | no | Default `39` (Premier League) |
| `SEASON` | no | e.g. `2025` — empty = auto |
| `SEEN_FILE` | no | File used to dedupe goals |

Copy `.env.example` and fill in values, or set them in your host (Render, Railway, VPS).

### 4. Run locally

```bash
pip install -r requirements.txt
export FOOTBALL_API_KEY=...
export TELEGRAM_BOT_TOKEN=...
export TELEGRAM_CHANNELS=@yourchannel
python main.py
```

### 5. Deploy on Render

This repo includes `render.yaml` as a **worker** service (long-running process).

1. New → Blueprint → connect this repo  
   **or** New → Background Worker → connect repo
2. Set env vars: `FOOTBALL_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHANNELS`
3. Deploy

**Note:** `seen_goals.json` is local. On free/ephemeral disks it resets on restart (you may re-post recent goals once). For persistence, attach a disk or switch storage later.

## How it works

1. `GET /fixtures?league=39&season=YYYY&live=all` — live PL matches  
2. For each fixture: `GET /fixtures/events?fixture=ID` — goals, cards, etc.  
3. New goal events (not in `seen_goals.json`) → Telegram HTML message  
4. Sleep `CHECK_INTERVAL` and repeat  

At 45s interval with a few live games, request usage stays modest. On free tier (100/day), use a larger interval or only run on match days.

## Other leagues

Set `LEAGUE_ID`:

| League | ID |
|--------|-----|
| Premier League | 39 |
| La Liga | 140 |
| Serie A | 135 |
| Bundesliga | 78 |
| Ligue 1 | 61 |
| Champions League | 2 |

## License

MIT — use and modify freely.
