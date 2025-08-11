
# NAS100 -> Telegram "ENTER NOW" Alert (Free setup)

## What you need
1) Telegram bot token and your chat ID
2) Render.com account (free) to host the webhook
3) TradingView alert(s)

## Steps (15 minutes)
**A. Telegram**
- In Telegram, talk to @BotFather → `/newbot` → copy the BOT TOKEN.
- Get your chat id: start a chat with your bot, send /start, then visit:
  https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates and copy `chat.id`.

**B. Deploy the webhook (Render)**
- Create a GitHub repo and upload these files: `app.py`, `requirements.txt`, `Procfile`.
- Render → New → Web Service → connect your repo.
- Environment: Python 3.11
- Set Environment Variables:
  - BOT_TOKEN = <your token>
  - CHAT_ID = <your chat id number>
  - WEBHOOK_SECRET = <any long random string>
  - (optional) MAX_ALERTS_PER_DAY=2, NEWS_BUFFER_MIN=15
- Deploy. Copy your service URL, e.g. `https://nas100-bridge.onrender.com`.

**C. TradingView (Pine)**
- Open one of the `.pine` files in TradingView Pine Editor and click "Add to chart".
  - `nq_enter_now_dual_alerts.pine` → requires 2 alerts (BUY + SELL).
  - `nq_enter_now_one_alert.pine` → works with a single alert (free plans).
- Create Alert:
  - Condition = the indicator
  - For dual: choose each alertcondition ("ENTER NOW (BUY)" and "ENTER NOW (SELL)")
  - For one-alert: choose "Any alert() function call"
  - Webhook URL = `https://YOUR-RENDER-URL/tv`
- In the code, replace `YOUR_WEBHOOK_SECRET` with the same secret you used on Render.

**D. Optional Admin**
POST to `/admin` with JSON:
`{"secret":"YOUR_WEBHOOK_SECRET","cmd":"done"}` to block further alerts today.
`{"secret":"YOUR_WEBHOOK_SECRET","cmd":"reset"}` to allow again.
`{"secret":"YOUR_WEBHOOK_SECRET","cmd":"status"}` to see counters.
`{"secret":"YOUR_WEBHOOK_SECRET","cmd":"addnews","start_utc":"2025-08-12T12:30:00Z","end_utc":"2025-08-12T13:15:00Z","note":"US CPI"}`

That's it. When the rules align on 30s/1m, you'll get a Telegram ping that says ENTER NOW (BUY/SELL).
