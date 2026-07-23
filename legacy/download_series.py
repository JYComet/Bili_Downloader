"""
下载B站系列视频 - 仅音频WAV
系列: https://space.bilibili.com/745493/lists/2060035?type=series (咩栗)
"""
import subprocess
import sys
from pathlib import Path

SERIES_URL = "https://space.bilibili.com/745493/lists/2060035?type=series"
OUTPUT_DIR = Path(r"\\RS3621\CompanyShare-Confidential\Persons\jiangyichen\videodownload\咩栗")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
COOKIES = "e:/Jioben/bili_cookies_netscape.txt"
START_INDEX = 571  # 从第20页开始

# Step 1: 统计总数 (不加cookies，否则列表返回空)
print("[Step 1] 统计系列视频总数...")
result = subprocess.run(
    ["yt-dlp", "--flat-playlist", "--print", "%(url)s", SERIES_URL],
    capture_output=True, text=True, timeout=300,
)
total = len([l for l in result.stdout.split("\n") if "/video/BV" in l])
print(f"  共 {total} 个视频\n")

if total == 0:
    print("[ERROR] 未获取到视频列表")
    sys.exit(1)

# Step 2: 下载 (用cookies)
print(f"[Step 2] 从第 {START_INDEX} 个开始下载 (仅音频WAV -> {OUTPUT_DIR})\n")

cmd = [
    "yt-dlp",
    "--cookies", COOKIES,
    "-f", "bestaudio",
    "--no-overwrites",
    "--extract-audio", "--audio-format", "wav", "--audio-quality", "0",
    "-o", str(OUTPUT_DIR / "%(title)s.%(ext)s"),
    "--sleep-requests", "5", "--sleep-interval", "8",
    "--retries", "10", "--extractor-retries", "10", "--fragment-retries", "10",
    "--playlist-start", str(START_INDEX),
    SERIES_URL,
]
result = subprocess.run(cmd)
print(f"\n完成! rc={result.returncode}")
print(f"文件: {OUTPUT_DIR.absolute()}")
