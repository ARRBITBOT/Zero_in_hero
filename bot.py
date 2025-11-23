
import asyncio
import requests
import time
from datetime import datetime
import os
import telegram  # pip install python-telegram-bot==20.7  ← важная версия!

# === БЕЗОПАСНЫЕ ТОКЕНЫ ===
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

# === НАСТРОЙКИ ===
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "BNBUSDT", "ADAUSDT", "AVAXUSDT", 
    "LINKUSDT", "LTCUSDT", "BCHUSDT", "DOTUSDT", "UNIUSDT", "NEARUSDT", "APTUSDT", "ARBUSDT",
    "OPUSDT", "INJUSDT", "SUIUSDT", "WIFUSDT", "FETUSDT", "GRTUSDT", "FILUSDT", "TRXUSDT",
    "ETCUSDT", "ATOMUSDT", "ICPUSDT", "HBARUSDT", "VETUSDT", "MKRUSDT", "AAVEUSDT", "COMPUSDT",
    "LDOUSDT", "TONUSDT", "XLMUSDT", "ALGOUSDT", "FTMUSDT", "GALAUSDT", "FLOWUSDT", "SANDUSDT",
    "MANAUSDT", "CHZUSDT", "AXSUSDT", "ENJUSDT", "ZILUSDT", "BATUSDT", "XTZUSDT", "EGLDUSDT",
    "THETAUSDT", "RUNEUSDT", "KAVAUSDT", "ROSEUSDT", "ONEUSDT", "CRVUSDT", "YFIUSDT", "SNXUSDT",
    "1INCHUSDT", "WOOUSDT", "ONDOUSDT", "ENAUSDT"]


TIMEFRAMES = ["1m", "5m", "15m"]
PRICE_CHANGE_THRESHOLD = 5.0
OI_CHANGE_THRESHOLD = 12.0
MIN_OI_USD = 2_000_000
USE_VOLUME_MULTIPLIER = True
VOLUME_MULTIPLIER = 2.0
CHECK_INTERVAL = 15

data_store = {}
bot = telegram.Bot(token=TELEGRAM_TOKEN)

# Исправлено: Binance теперь возвращает openInterest как строку!
def get_open_interest(symbol):
    try:
        resp = requests.get(f"https://fapi.binance.com/fapi/v1/openInterest?symbol={symbol}", timeout=10).json()
        oi = float(resp["openInterest"])
        return oi * VOLUME_MULTIPLIER if USE_VOLUME_MULTIPLIER else oi
    except:
        return 0.0

def get_current_price(symbol):
    try:
        resp = requests.get(f"https://fapi.binance.com/fapi/v1/ticker/price?symbol={symbol}", timeout=10).json()
        return float(resp["price"])
    except:
        return None

def get_liquidations(symbol, minutes=5):
    try:
        resp = requests.get(f"https://fapi.binance.com/fapi/v1/forceOrders?symbol={symbol}&limit=500", timeout=10).json()
        cutoff = time.time() * 1000 - minutes * 60 * 1000
        total = 0.0
        for order in resp:
            if int(order["time"]) > cutoff:
                total += float(order["qty"]) * float(order["price"])
        return round(total / 1_000_000, 2)
    except:
        return 0.0

async def send_alert(symbol, tf, direction, price_ch, oi_up, oi_drop, liq):
    text = f"""
🚨 РАЗВОРОТ ПО OI!

{symbol} | {tf}
{direction}
Цена: {price_ch:+.2f}%
OI +{oi_up:.1f}% → упал -{oi_drop:.1f}%
Ликвидации (5м): ${liq}M

{datetime.now().strftime('%H:%M:%S')}
Контр-тренд в деле!
"""
    try:
        await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=text.strip(), disable_notification=False)
    except Exception as e:
        print("Ошибка отправки в ТГ:", e)

async def monitor():
    global data_store
    print("Бот запущен — ловим развороты по OI 24/7...")
    while True:
        try:
            for symbol in SYMBOLS:
                if not symbol.endswith("USDT"): continue
                
                price = get_current_price(symbol)
                oi = get_open_interest(symbol)
                if not price or oi < MIN_OI_USD: continue

                if symbol not in data_store:
                    data_store[symbol] = {"last_alert": 0, "history": {tf: {"prices": [], "ois": [], "peak_oi": 0} for tf in TIMEFRAMES}}

                for tf in TIMEFRAMES:
                    minutes = {"1m":1, "5m":5, "15m":15}[tf]
                    store = data_store[symbol]["history"][tf]
                    store["prices"].append(price)
                    store["ois"].append(oi)

                    if len(store["prices"]) > minutes + 10:
                        store["prices"].pop(0)
                        store["ois"].pop(0)
                    if len(store["prices"]) < minutes + 1: continue

                    old_price = store["prices"][-minutes-1]
                    old_oi = store["ois"][-minutes-1]
                    if old_price == 0: continue

                    price_change = (price - old_price) / old_price * 100
                    oi_change = (oi - old_oi) / old_oi * 100 if old_oi > 0 else 0

                    if oi > store["peak_oi"]:
                        store["peak_oi"] = oi

                    if abs(price_change) >= PRICE_CHANGE_THRESHOLD and abs(oi_change) >= OI_CHANGE_THRESHOLD:
                        oi_drop = (store["peak_oi"] - oi) / store["peak_oi"] * 100 if store["peak_oi"] > 0 else 0
                        if oi_drop >= 3.0 and time.time() - data_store[symbol]["last_alert"] > 600:
                            direction = "ПАМП → ШОРТ" if price_change > 0 else "ДАМП → ЛОНГ"
                            liq = get_liquidations(symbol, 5)
                            await send_alert(symbol, tf, direction, price_change, oi_change, oi_drop, liq)
                            data_store[symbol]["last_alert"] = time.time()
                            store["peak_oi"] = oi  # сброс пика

            await asyncio.sleep(CHECK_INTERVAL)
        except Exception as e:
            print("Ошибка в цикле:", e)
            await asyncio.sleep(10)

# Запуск без if _name_
asyncio.run(monitor())
