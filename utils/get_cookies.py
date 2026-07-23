"""
用 Playwright 复用 Edge 用户配置 → 提取 B站 cookies → Netscape 格式
"""
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

COOKIE_FILE = Path(r"e:\Jioben\bili_cookies_netscape.txt")

with sync_playwright() as p:
    print("正在启动 Edge (使用你的用户配置)...")
    try:
        context = p.chromium.launch_persistent_context(
            user_data_dir=r"C:\Users\MSI\AppData\Local\Microsoft\Edge\User Data",
            channel="msedge",
            headless=False,
        )
    except Exception:
        print("[WARN] 无法复用Edge配置(可能Edge正在运行)")
        print("[Fallback] 启动独立浏览器，需要你手动登录...")
        browser = p.chromium.launch(channel="msedge", headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto("https://www.bilibili.com/", wait_until="networkidle")
        print("请在浏览器中登录B站，然后回到这里...")
        print("等待 60 秒供你登录...")
        time.sleep(60)

    page = context.pages[0] if context.pages else context.new_page()
    page.goto("https://www.bilibili.com/", wait_until="networkidle")
    time.sleep(3)

    cookies = context.cookies()
    bili_cookies = [c for c in cookies if "bilibili" in c.get("domain", "")]

    with open(COOKIE_FILE, "w", encoding="utf-8") as f:
        f.write("# Netscape HTTP Cookie File\n")
        f.write("# Extracted via Playwright\n\n")
        for c in bili_cookies:
            domain = c["domain"]
            secure = "TRUE" if c.get("secure", False) else "FALSE"
            expires = str(int(c.get("expires", 0))) if c.get("expires", -1) > 0 else "0"
            path = c.get("path", "/")
            f.write(f"{domain}\tTRUE\t{path}\t{secure}\t{expires}\t{c['name']}\t{c['value']}\n")

    names = {c["name"] for c in bili_cookies}
    print(f"获取了 {len(bili_cookies)} 个 bilibili cookies")
    print(f"  SESSDATA: {'OK' if 'SESSDATA' in names else 'MISSING'}")
    print(f"  bili_jct: {'OK' if 'bili_jct' in names else 'MISSING'}")
    print(f"  DedeUserID: {'OK' if 'DedeUserID' in names else 'MISSING'}")

    context.close()

print(f"\nCookies -> {COOKIE_FILE}")
