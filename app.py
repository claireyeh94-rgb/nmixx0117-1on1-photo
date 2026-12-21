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
current_status = {"variants": {}, "total_sold": 0, "last_check": "尚未開始"}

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

def get_variant_name(v):
    return v.get("option1") or v.get("title") or str(v.get("id"))

def monitor_loop():
    last_sold_map = None
    while True:
        try:
            nocache_url = f"{API_URL}?_={int(time.time() * 1000)}"
            res = requests.get(nocache_url, headers=HEADERS, timeout=15)
            res.raise_for_status()
            data = res.json()

            variants = data.get("variants", [])
            now_map = {}
            for v in variants:
                name = get_variant_name(v)
                inv_qty = v.get("inventory_quantity", 0)
                sold = abs(inv_qty) if inv_qty < 0 else 0
                now_map[name] = sold

            now_str = get_taiwan_time()
            current_status["last_check"] = now_str

            if last_sold_map is None:
                last_sold_map = now_map.copy()
                total = sum(last_sold_map.values())
                current_status["variants"] = last_sold_map.copy()
                current_status["total_sold"] = total
                detail_lines = "\n".join([f"• {k}：**{v} 張**" for k, v in last_sold_map.items()])
                print(f"[{now_str}] 監控啟動，初始總銷量: {total} 張")
                send_discord_notify(
                    f"🟢 **[{TITLE}] Render 雲端監控已啟動（分成員）**\n"
                    f"時間：`{now_str}`\n"
                    f"{detail_lines}\n"
                    f"━━━━━━━━━━\n"
                    f"總銷量：**{total} 張**"
                )
            else:
                changes = []
                total_diff = 0
                for name, sold in now_map.items():
                    prev = last_sold_map.get(name, 0)
                    if sold > prev:
                        diff = sold - prev
                        last_sold_map[name] = sold
                        total_diff += diff
                        changes.append(f"• {name}：**+{diff} 張**（累計 {sold} 張）")

                if changes:
                    total = sum(last_sold_map.values())
                    current_status["variants"] = last_sold_map.copy()
                    current_status["total_sold"] = total
                    change_text = "\n".join(changes)
                    msg = (
                        f"📈 **{TITLE} 銷量更新**\n"
                        f"時間：`{now_str}`\n"
                        f"{change_text}\n"
                        f"━━━━━━━━━━\n"
                        f"總銷量：**{total} 張**（本次共 +{total_diff} 張）"
                    )
                    if total_diff >= 20:
                        msg = "🚨 **偵測到大單！**\n" + msg
                    send_discord_notify(msg)
                    print(f"[{now_str}] 更新 +{total_diff} 張，總銷量: {total} 張")
                else:
                    print(f"[{now_str}] 無新增銷量")
        except Exception as e:
            print(f"[{get_taiwan_time()}] 抓取錯誤: {e}")
        time.sleep(15)

threading.Thread(target=monitor_loop, daemon=True).start()

@app.route("/")
def home():
    lines = [f"{TITLE} 監控運行中（分成員）！", ""]
    for k, v in current_status["variants"].items():
        lines.append(f"- {k}：{v} 張")
    lines.append("")
    lines.append(f"總銷量：{current_status['total_sold']} 張")
    lines.append(f"最後檢查時間：{current_status['last_check']}")
    return "\n".join(lines), 200, {"Content-Type": "text/plain; charset=utf-8"}

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
