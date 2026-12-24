# pl-goals-bot

Telegram bot that posts **Premier League goals** in near real time.

Supports three data providers so you can use a **free current-season** API:

| Provider | Env `PROVIDER` | Free current season? | Speed |
|----------|----------------|----------------------|--------|
| **[KickoffAPI](https://kickoffapi.com)** | `kickoff` (default) | Yes (100 req/day) | Fastest |
| **[Footballdata.io](https://footballdata.io)** | `footballdataio` | Yes (~2k req/month) | ~1–3 min |
| [API-Football](https://www.api-football.com) | `apifootball` | No (2022–2024 only) | Fast if paid |

## Deploy on Railway + KickoffAPI (recommended)

1. Free KickoffAPI key: [kickoffapi.com](https://kickoffapi.com) → My API Keys → copy full key  
2. Telegram bot via [@BotFather](https://t.me/BotFather); add the bot as admin to your channel  
3. Deploy:

### Steps

1. Go to [railway.app](https://railway.app) → login with **GitHub**  
2. **New Project** → **Deploy from GitHub repo** → select `Hod177/pl-goals-bot`  
3. Open the service → **Variables** → add:

| Variable | Value |
|----------|--------|
| `PROVIDER` | `kickoff` |
| `KICKOFF_API_KEY` | your full KickoffAPI key |
| `TELEGRAM_BOT_TOKEN` | from BotFather |
| `TELEGRAM_CHANNELS` | `@yourchannel` (or chat id) |
| `CHECK_INTERVAL` | `45` (optional; seconds) |

4. **Settings** → **Start Command** → set to:

```text
python main.py
```

(If Railway detects a web service, turn off public networking / HTTP — this is a worker, not a website.)

5. Deploy / wait for logs. You should see:

```text
⚽ Premier League Goals Bot
Provider: kickoff
```

When no matches are live it logs `No live PL matches` — that is normal.

### Free tier tip

KickoffAPI Hobby = **100 requests/day**. With `CHECK_INTERVAL=45` you get roughly ~2 hours of continuous polling per day, or a full match day if you only run during PL hours. Upgrade KickoffAPI or raise interval if you hit the daily wall.

## Local run

```bash
export PROVIDER=kickoff
export KICKOFF_API_KEY=your_key
export TELEGRAM_BOT_TOKEN=...
export TELEGRAM_CHANNELS=@yourchannel
pip install -r requirements.txt
python main.py
```

## Footballdata.io alternative

```bash
export PROVIDER=footballdataio
export FOOTBALLDATAIO_API_KEY=...
# same Telegram vars
python main.py
```

Premier League id on Footballdata.io is **15** (set automatically).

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

## Example Telegram message

```
⚽ GOAL! · Premier League

Arsenal 2 - 1 Chelsea
⏱ 67' · Arsenal
👤 Bukayo Saka
🅰️ Assist: Martin Ødegaard
```

## License

MIT
