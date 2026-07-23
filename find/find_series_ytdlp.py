"""
用 yt-dlp 诊断: 找到直播回放系列
"""
import subprocess
import sys
import urllib.parse

USER = "18117582005"
PASS = "427jyc666"
UP_UID = "745493"

def run_ytdlp(args, timeout=120):
    cmd = ["yt-dlp", "-u", USER, "-p", PASS] + args
    print(f"\n[CMD] yt-dlp {' '.join(args)}")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if result.stdout:
        print(f"[STDOUT]\n{result.stdout[-2000:]}")
    if result.stderr:
        # 只打印非进度行
        stderr_lines = [l for l in result.stderr.split("\n") if not l.startswith("[download") and "ETA" not in l]
        if stderr_lines:
            print(f"[STDERR]\n{chr(10).join(stderr_lines[-20:])}")
    return result

# 1. 尝试不同的系列URL格式
print("=" * 60)
print("测试1: 系列URL (season_id from page)")
print("=" * 60)

season_ids = [820562, 506272, 5554124, 5840232, 8218519, 7928127]
for sid in season_ids:
    url = f"https://space.bilibili.com/{UP_UID}/channel/seriesdetail?sid={sid}"
    result = subprocess.run(
        ["yt-dlp", "-u", USER, "-p", PASS,
         "--flat-playlist", "--print", "%(title)s",
         "--playlist-end", "5", url],
        capture_output=True, text=True, timeout=60,
    )
    # 检查是否有有效输出
    titles = [l.strip() for l in result.stdout.split("\n") if l.strip() and not l.startswith("ERROR")]
    if titles and titles[0] != "NA":
        print(f"\nsid={sid}: 有 {len(titles)} 个视频")
        for t in titles[:10]:
            print(f"  - {t}")
    else:
        print(f"sid={sid}: 无内容或失败")

# 2. 尝试 medialist URL
print("\n" + "=" * 60)
print("测试2: 空间直播回放相关")
print("=" * 60)

# URL编码关键词
kw = urllib.parse.quote("直播回放")
urls = [
    f"https://space.bilibili.com/{UP_UID}/video?keyword={kw}&order=pubdate",
    f"https://api.bilibili.com/x/space/wbi/arc/search?mid={UP_UID}&keyword={kw}&ps=5",
]

for url in urls:
    result = subprocess.run(
        ["yt-dlp", "-u", USER, "-p", PASS,
         "--flat-playlist", "--print", "%(title)s",
         "--playlist-end", "5", url],
        capture_output=True, text=True, timeout=60,
    )
    titles = [l.strip() for l in result.stdout.split("\n") if l.strip() and not l.startswith("ERROR")]
    print(f"\n{url[:80]}...")
    print(f"  结果: {len(titles)} 个")
    for t in titles[:5]:
        print(f"  - {t}")

# 3. 直接用视频URL，看yt-dlp能否提取系列信息
print("\n" + "=" * 60)
print("测试3: 从视频URL提取系列/播放列表")
print("=" * 60)

result = subprocess.run(
    ["yt-dlp", "-u", USER, "-p", PASS,
     "--flat-playlist", "--print", "%(playlist_title)s|||%(playlist_id)s|||%(playlist_count)s",
     "https://www.bilibili.com/video/BV1UbVU69EXE/"],
    capture_output=True, text=True, timeout=30,
)
print(f"播放列表信息: {result.stdout.strip()}")

# 4. 尝试获取空间所有系列
print("\n" + "=" * 60)
print("测试4: 空间系列URL")
print("=" * 60)

series_urls = [
    f"https://space.bilibili.com/{UP_UID}/channel/series",
    f"https://space.bilibili.com/{UP_UID}/series",
]
for url in series_urls:
    result = subprocess.run(
        ["yt-dlp", "-u", USER, "-p", PASS,
         "--flat-playlist", "--print", "%(title)s",
         "--playlist-end", "5", url],
        capture_output=True, text=True, timeout=60,
    )
    print(f"\n{url}:")
    print(f"  stdout: {result.stdout[:500]}")
    print(f"  stderr: {result.stderr[:500]}")
