
import os, json, sqlite3, datetime
from fastapi import FastAPI, Request, HTTPException
import uvicorn
import requests
from zoneinfo import ZoneInfo

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = int(os.getenv("CHAT_ID", "0"))
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "change_me")

TZ = ZoneInfo("Europe/London")
MAX_ALERTS_PER_DAY = int(os.getenv("MAX_ALERTS_PER_DAY", "2"))
NEWS_BUFFER_MIN = int(os.getenv("NEWS_BUFFER_MIN", "15"))
DB_PATH = "state.db"

TELEGRAM_API = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS news_windows (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        start_utc TEXT NOT NULL,
        end_utc TEXT NOT NULL,
        note TEXT)""")
    conn.commit()
    conn.close()

def get_kv(key, default=None):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT v FROM kv WHERE k=?", (key,))
    row = c.fetchone()
    conn.close()
    return json.loads(row[0]) if row else default

def set_kv(key, value):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO kv (k,v) VALUES (?,?)", (key, json.dumps(value)))
    conn.commit()
    conn.close()

def today_key():
    now = datetime.datetime.now(TZ)
    return f"count:{now.date().isoformat()}"

def inc_count():
    key = today_key()
    count = (get_kv(key, 0) or 0) + 1
    set_kv(key, count)
    return count

def get_count():
    return get_kv(today_key(), 0) or 0

def set_done_today(flag=True):
    now = datetime.datetime.now(TZ)
    set_kv(f"done:{now.date().isoformat()}", flag)

def is_done_today():
    now = datetime.datetime.now(TZ)
    return bool(get_kv(f"done:{now.date().isoformat()}", False))

def clear_today():
    set_kv(today_key(), 0)
    set_done_today(False)

def list_news_windows():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, start_utc, end_utc, note FROM news_windows ORDER BY start_utc")
    rows = c.fetchall()
    conn.close()
    return rows

def add_news_window(start_utc_iso, end_utc_iso, note=None):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO news_windows (start_utc, end_utc, note) VALUES (?,?,?)",
              (start_utc_iso, end_utc_iso, note))
    conn.commit()
    conn.close()

def delete_news_window(row_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM news_windows WHERE id=?", (row_id,))
    conn.commit()
    conn.close()

def within_news_window(now_utc):
    rows = list_news_windows()
    for _id, start_iso, end_iso, _note in rows:
        start = datetime.datetime.fromisoformat(start_iso.replace("Z","+00:00"))
        end = datetime.datetime.fromisoformat(end_iso.replace("Z","+00:00"))
        start -= datetime.timedelta(minutes=NEWS_BUFFER_MIN)
        end   += datetime.timedelta(minutes=NEWS_BUFFER_MIN)
        if start <= now_utc <= end:
            return True
    return False

def tg_send(text):
    if not BOT_TOKEN or not CHAT_ID:
        return
    data = {"chat_id": CHAT_ID, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    try:
        requests.post(TELEGRAM_API, json=data, timeout=10)
    except Exception:
        pass

app = FastAPI()

@app.on_event("startup")
def _startup():
    init_db()

@app.get("/")
def root():
    return {"ok": True, "service": "tv-telegram-bridge"}

@app.post("/tv")
async def tv_webhook(request: Request):
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(400, "Invalid JSON")

    if payload.get("secret") != WEBHOOK_SECRET:
        raise HTTPException(403, "Bad secret")

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_local = now_utc.astimezone(TZ)

    if is_done_today():
        return {"ok": True, "skipped": "done_toggle"}

    if within_news_window(now_utc):
        tg_send(f"⛔ <b>Alert blocked by news window</b>\n{now_local.strftime('%Y-%m-%d %H:%M:%S %Z')}\n"
                f"Symbol: {payload.get('symbol','NAS100')}\nNote: {payload.get('note','')}")
        return {"ok": True, "skipped": "news"}

    count = get_count()
    if count >= MAX_ALERTS_PER_DAY:
        return {"ok": True, "skipped": "daily_cap"}

    msg = [
        "📣 <b>NAS100 Alert</b>",
        now_local.strftime('%Y-%m-%d %H:%M:%S %Z'),
        f"Symbol: {payload.get('symbol','NAS100')}",
        f"Timeframe: {payload.get('tf','')}",
        f"Direction: {payload.get('dir','')}",
        f"Note: {payload.get('note','')}",
        f"Price: {payload.get('price','')}",
        "",
        f"Count today: {count+1}/{MAX_ALERTS_PER_DAY}  •  News buffer: ±{NEWS_BUFFER_MIN}m"
    ]
    tg_send("\n".join([line for line in msg if line.strip() != ""]))

    inc_count()
    return {"ok": True}

@app.post("/admin")
async def admin(request: Request):
    data = await request.json()
    cmd = (data.get("cmd") or "").strip().lower()

    if data.get("secret") != WEBHOOK_SECRET:
        raise HTTPException(403, "Bad secret")

    if cmd == "status":
        rows = list_news_windows()
        txt = [f"🔎 <b>Status</b>",
               f"Count today: {get_count()}/{MAX_ALERTS_PER_DAY}",
               f"Done toggle: {'ON' if is_done_today() else 'OFF'}",
               f"News windows (UTC, ±{NEWS_BUFFER_MIN}m applied):"]
        if rows:
            for _id, s, e, note in rows:
                txt.append(f"#{_id} {s} → {e}  {('• '+note) if note else ''}")
        else:
            txt.append("(none)")
        tg_send("\n".join(txt))
        return {"ok": True}

    if cmd == "done":
        set_done_today(True)
        tg_send("✅ Done for today. Further alerts blocked.")
        return {"ok": True}

    if cmd == "reset":
        clear_today()
        tg_send("🔄 Counters reset for today. Alerts allowed.")
        return {"ok": True}

    if cmd == "addnews":
        start_utc = data.get("start_utc")
        end_utc = data.get("end_utc")
        note = data.get("note")
        if not (start_utc and end_utc):
            raise HTTPException(400, "Missing start_utc/end_utc")
        add_news_window(start_utc, end_utc, note)
        tg_send(f"📝 Added news window: {start_utc} → {end_utc} {('• '+note) if note else ''}")
        return {"ok": True}

    if cmd == "delnews":
        row_id = int(data.get("id", 0))
        delete_news_window(row_id)
        tg_send(f"🗑️ Deleted news window #{row_id}")
        return {"ok": True}

    raise HTTPException(400, "Unknown cmd")

if __name__ == "__main__":
    uvicorn.run("app:app", host="0.0.0.0", port=int(os.getenv("PORT", 8000)))
