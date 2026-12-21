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
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate, br",
    "Referer": "https://www.kmonstar.com.tw/",
    "Origin": "https://www.kmonstar.com.tw",
    "Sec-Ch-Ua": '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
}

app = Flask(__name__)
current_status = {
    "variants": {},
    "total_sold": 0,
    "last_check": "尚未開始",
    "last_error": "無",
}


def log(msg):
    print(msg, flush=True)


def get_taiwan_time():
    tz = timezone(timedelta(hours=8))
    return datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S")


def create_session():
    s = requests.Session()
    s.headers.update(HEADERS)
    return s


def send_discord_notify(message):
    if not DISCORD_WEBHOOK:
        log("[警告] 未設定 DISCORD_WEBHOOK_URL，略過發送通知。")
        return
    try:
        r = requests.post(DISCORD_WEBHOOK, json={"content": message}, timeout=10)
        log(f"[Discord] 狀態碼: {r.status_code}")
    except Exception as e:
        log(f"[Discord 錯誤] {e}")


def get_variant_name(v):
    return v.get("option1") or v.get("title") or str(v.get("id"))


def monitor_loop():
    last_sold_map = None
    session = create_session()
    fail_count = 0
    log(f"[{get_taiwan_time()}] 背景監控執行緒已啟動，準備抓取: {API_URL}")

    while True:
        now_str = get_taiwan_time()
        try:
            nocache_url = f"{API_URL}?_={int(time.time() * 1000)}"
            res = session.get(nocache_url, timeout=(10, 15))
            log(f"[{now_str}] HTTP 狀態碼: {res.status_code}")
            res.raise_for_status()
            data = res.json()

            fail_count = 0
            variants = data.get("variants", [])
            now_map = {}
            for v in variants:
                name = get_variant_name(v)
                inv_qty = v.get("inventory_quantity", 0)
                sold = abs(inv_qty) if inv_qty < 0 else 0
                now_map[name] = sold

            current_status["last_check"] = now_str
            current_status["last_error"] = "無"

            if last_sold_map is None:
                last_sold_map = now_map.copy()
                total = sum(last_sold_map.values())
                current_status["variants"] = last_sold_map.copy()
                current_status["total_sold"] = total
                detail_lines = "\n".join(
                    [f"• {k}：**{v} 張**" for k, v in last_sold_map.items()]
                )
                log(f"[{now_str}] 監控啟動成功，初始總銷量: {total} 張")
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
                    log(f"[{now_str}] 更新 +{total_diff} 張，總銷量: {total} 張")
                else:
                    log(f"[{now_str}] 無新增銷量")
        except Exception as e:
            fail_count += 1
            err_msg = f"{type(e).__name__}: {e}"
            current_status["last_check"] = now_str
            current_status["last_error"] = err_msg
            log(f"[{now_str}] 抓取錯誤 ({fail_count}) -> {err_msg}")
            if fail_count >= 3:
                log(f"[{now_str}] 連續失敗 {fail_count} 次，重建 Session")
                session.close()
                session = create_session()
                fail_count = 0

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
    lines.append(f"最後錯誤訊息：{current_status['last_error']}")
    return "\n".join(lines), 200, {"Content-Type": "text/plain; charset=utf-8"}


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
