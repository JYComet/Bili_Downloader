"""
诊断: 找到 BV1UbVU69EXE 所在的系列/列表位置
"""
import re
import json
from pathlib import Path
from curl_cffi import requests

COOKIE_FILE = Path(r"e:\Jioben\.bili_cookies")
VIDEO_BVID = "BV1UbVU69EXE"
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
    "Referer": "https://www.bilibili.com/",
}

print("=" * 60)
print("1. 获取视频页 HTML，查找系列信息")
print("=" * 60)

resp = requests.get(
    f"https://www.bilibili.com/video/{VIDEO_BVID}/",
    cookies=cookies,
    headers=HEADERS,
    impersonate="chrome124",
    timeout=30,
)

html = resp.text
print(f"HTML 长度: {len(html)}")

# 查找 __INITIAL_STATE__
match = re.search(r'window\.__INITIAL_STATE__\s*=\s*({.*?});\s*\(function', html, re.DOTALL)
if not match:
    match = re.search(r'window\.__INITIAL_STATE__\s*=\s*({.*?});', html, re.DOTALL)

if match:
    try:
        data = json.loads(match.group(1))
        print("\n[OK] 找到 __INITIAL_STATE__")
        # 查找所有可能与系列相关的key
        for key in data:
            if any(kw in str(key).lower() for kw in ['series', 'season', 'list', 'collection', 'playlist', 'section']):
                val = data[key]
                val_str = str(val)
                if len(val_str) > 500:
                    val_str = val_str[:500] + "..."
                print(f"  {key}: {val_str}")
    except Exception as e:
        print(f"  JSON解析失败: {e}")

# 全文中搜索 series 相关内容
print("\n--- 搜索 'series' 关键词 ---")
for m in re.finditer(r'"[^"]*series[^"]*"[^:]*:\s*(\d+)', html, re.IGNORECASE):
    print(f"  {m.group(0)}")

print("\n--- 搜索 'season' 关键词 ---")
for m in re.finditer(r'"[^"]*season[^"]*"[^:]*:\s*(\d+)', html, re.IGNORECASE):
    print(f"  {m.group(0)}")

# ==========================================
print("\n" + "=" * 60)
print("2. 尝试 B站 API: 获取UP主系列列表")
print("=" * 60)

# 获取WBI keys
resp_nav = requests.get(
    "https://api.bilibili.com/x/web-interface/nav",
    cookies=cookies,
    headers=HEADERS,
    impersonate="chrome124",
    timeout=30,
)
nav_data = resp_nav.json()
print(f"登录状态: {'已登录' if nav_data['data'].get('isLogin') else '未登录'}")

# 尝试系列列表API
import time
import hashlib
import urllib.parse

# WBI sign
img_url = nav_data["data"]["wbi_img"]["img_url"]
sub_url = nav_data["data"]["wbi_img"]["sub_url"]
img_key = img_url.split("/")[-1].split(".")[0]
sub_key = sub_url.split("/")[-1].split(".")[0]
mix_key = "".join(img_key[i] + sub_key[i] for i in range(min(len(img_key), len(sub_key))))[:32]

# 测试多个可能的API
apis = [
    # 系列列表
    f"https://api.bilibili.com/x/series/series_list?mid={UP_UID}",
    f"https://api.bilibili.com/x/polymer/space/seasons_series_list?mid={UP_UID}&page_num=1&page_size=20",
    # 直播回放列表
    f"https://api.bilibili.com/x/space/live/replay?mid={UP_UID}&ps=10&pn=1",
    # 合集列表
    f"https://api.bilibili.com/x/v1/medialist/info?type=1&biz_id={UP_UID}",
]

for api_url in apis:
    print(f"\n请求: {api_url}")
    params = {}
    if "?" in api_url:
        base, qs = api_url.split("?", 1)
        api_url = base
        params = dict(urllib.parse.parse_qsl(qs))

    # WBI sign
    all_params = {**params, "wts": int(time.time())}
    sorted_params = sorted(all_params.items(), key=lambda x: x[0])
    query_str = urllib.parse.urlencode(sorted_params)
    sign_str = query_str + mix_key
    all_params["w_rid"] = hashlib.md5(sign_str.encode()).hexdigest()

    try:
        resp = requests.get(
            api_url, params=all_params,
            cookies=cookies, headers=HEADERS,
            impersonate="chrome124", timeout=30,
        )
        data = resp.json()
        code = data.get("code", -1)
        msg = data.get("message", "")
        print(f"  code={code}, message={msg}")
        if code == 0:
            # 打印部分数据
            data_str = json.dumps(data["data"], ensure_ascii=False)
            if len(data_str) > 500:
                data_str = data_str[:500] + "..."
            print(f"  data: {data_str}")
    except Exception as e:
        print(f"  请求失败: {e}")
