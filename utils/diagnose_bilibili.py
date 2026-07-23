"""诊断脚本 - 查看B站空间页实际返回什么"""
from curl_cffi import requests
from pathlib import Path
import re

COOKIE_FILE = Path(r"e:\Jioben\.bili_cookies")
UP_UID = "745493"

# 解析cookies
text = COOKIE_FILE.read_text(encoding="utf-8")
cookies = {}
for line in text.strip().split("\n"):
    if line.startswith("#") or not line.strip():
        continue
    parts = line.split("\t")
    if len(parts) >= 7:
        cookies[parts[5]] = parts[6]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

# 分别测试不同URL
urls = [
    f"https://space.bilibili.com/{UP_UID}/video",
    f"https://space.bilibili.com/{UP_UID}/video?keyword=%E7%9B%B4%E6%92%AD%E5%9B%9E%E6%94%BE",
]

for url in urls:
    print(f"\n{'='*60}")
    print(f"URL: {url}")
    resp = requests.get(url, cookies=cookies, headers=HEADERS, impersonate="chrome124", timeout=30)
    html = resp.text
    print(f"Status: {resp.status_code}, Length: {len(html)}")

    # 查找关键标记
    for pattern in ["__INITIAL_STATE__", "__NEXT_DATA__", "videoData", "vlist", "bvid", "listData"]:
        if pattern in html:
            # 找到后截取周围100字符
            idx = html.find(pattern)
            print(f"  Found '{pattern}' at pos {idx}: ...{html[max(0,idx-20):idx+150]}...")
        else:
            print(f"  NOT found: '{pattern}'")

    # 查找所有BV号
    bvids = re.findall(r'BV[\w]+', html)
    print(f"  BVIDs found: {len(bvids)}")
    if bvids:
        for bv in bvids[:5]:
            print(f"    {bv}")
