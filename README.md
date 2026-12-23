# pl-goals-bot

Telegram bot that posts **Premier League goals** in near real time.

Supports three data providers so you can use a **free current-season** API:

| Provider | Env `PROVIDER` | Free current season? | Speed |
|----------|----------------|----------------------|--------|
| **[KickoffAPI](https://kickoffapi.com)** | `kickoff` (default) | Yes (100 req/day) | Fastest |
| **[Footballdata.io](https://footballdata.io)** | `footballdataio` | Yes (~2k req/month) | ~1–3 min |
| [API-Football](https://www.api-football.com) | `apifootball` | No (2022–2024 only) | Fast if paid |

## Quick start (KickoffAPI)

1. Free key: [kickoffapi.com](https://kickoffapi.com) (no card)
2. Telegram bot via [@BotFather](https://t.me/BotFather); add bot to your channel
3. Env:

```bash
export PROVIDER=kickoff
export KICKOFF_API_KEY=ko_live_...
export TELEGRAM_BOT_TOKEN=123:ABC...
export TELEGRAM_CHANNELS=@yourchannel
pip install -r requirements.txt
python main.py
```

## Footballdata.io

```bash
export PROVIDER=footballdataio
export FOOTBALLDATAIO_API_KEY=fd_live_...
export TELEGRAM_BOT_TOKEN=...
export TELEGRAM_CHANNELS=@yourchannel
python main.py
```

Premier League id on Footballdata.io is **15** (set automatically).

## Example Telegram message

```
⚽ GOAL! · Premier League

Arsenal 2 - 1 Chelsea
⏱ 67' · Arsenal
👤 Bukayo Saka
🅰️ Assist: Martin Ødegaard
```

## Env reference

| Variable | Required | Description |
|----------|----------|-------------|
| `PROVIDER` | no | `kickoff` (default), `footballdataio`, or `apifootball` |
| `KICKOFF_API_KEY` | if kickoff | From kickoffapi.com |
| `FOOTBALLDATAIO_API_KEY` | if footballdataio | From footballdata.io |
| `FOOTBALL_API_KEY` | if apifootball | From api-football.com |
| `TELEGRAM_BOT_TOKEN` | yes | BotFather token |
| `TELEGRAM_CHANNELS` | yes | Comma-separated `@channel` or chat ids |
| `CHECK_INTERVAL` | no | Seconds between polls (default 60) |
| `LEAGUE_ID` | no | Override league id |

## Deploy (Render)

Use a **Background Worker**. Set the same env vars. See `render.yaml`.

**Tip:** Free KickoffAPI = 100 calls/day. With `CHECK_INTERVAL=90` and only polling when PL is live, that lasts a full match day.

## License

MIT
