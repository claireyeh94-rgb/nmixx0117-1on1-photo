import os
import time
import threading
import requests
from datetime import datetime, timezone, timedelta
from urllib.parse import quote
from flask import Flask

TITLE = "NMIXX 1:1 拍立得合照"
path = "應募-270117-nmixx-6th-ep-strange-muse-11-拍立得合照活動-in-taipei.json"
API_URL = f"https://www.kmonstar.com.tw/products/{quote(path)}"
DISCORD_WEBHOOK = os.environ.get("DISCORD_WEBHOOK_URL")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
}

app = Flask(__name__)
current_status = {"total_sold": 0, "last_check": "尚未開始"}

def get_taiwan_time():
    tz = timezone(timedelta(hours=8))
    return datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S")

def send_discord_notify(message):
    if not DISCORD_WEBHOOK:
        print("未設定 DISCORD_WEBHOOK_URL，略過發送通知。")
        return
    try:
        requests.post(DISCORD_WEBHOOK, json={"content": message}, timeout=10)
    except Exception as e:
        print(f"Discord 通知發送失敗: {e}")

def monitor_loop():
    last_sold = None
    while True:
        try:
            nocache_url = f"{API_URL}?_={int(time.time() * 1000)}"
            res = requests.get(nocache_url, headers=HEADERS, timeout=15)
            res.raise_for_status()
            data = res.json()

            inv_qty = data["variants"][0]["inventory_quantity"]
            sold = abs(inv_qty) if inv_qty < 0 else 0
            now_str = get_taiwan_time()
            current_status["last_check"] = now_str

            if last_sold is None:
                last_sold = sold
                current_status["total_sold"] = sold
                print(f"[{now_str}] 監控啟動，初始總銷量: {sold} 張")
                send_discord_notify(f"🟢 **[{TITLE}] Render 雲端監控已啟動**\n時間：`{now_str}`\n目前總銷量：**{sold} 張**")
            elif sold > last_sold:
                diff = sold - last_sold
                last_sold = sold
                current_status["total_sold"] = sold
                msg = f"📈 **{TITLE} 銷量更新**\n時間：`{now_str}`\n新增：**+{diff} 張**\n目前總銷量：**{sold} 張**"
                if diff >= 20:
                    msg = "🚨 **偵測到大單！**\n" + msg
                send_discord_notify(msg)
                print(f"[{now_str}] 新增 +{diff} 張，總銷量: {sold} 張")
            else:
                print(f"[{now_str}] 略過（回傳 {sold}，目前最高 {last_sold}）")
        except Exception as e:
            print(f"[{get_taiwan_time()}] 抓取錯誤: {e}")
        time.sleep(15)

threading.Thread(target=monitor_loop, daemon=True).start()

@app.route("/")
def home():
    return (
        f"{TITLE} 監控運行中！\n"
        f"目前總銷量：{current_status['total_sold']} 張\n"
        f"最後檢查時間：{current_status['last_check']}"
    ), 200, {"Content-Type": "text/plain; charset=utf-8"}

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
