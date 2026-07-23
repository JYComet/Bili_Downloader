#!/usr/bin/env python3
"""
B站视频/音频下载器 (CLI)
========================
用法:
  python bili_cli.py tasks/纱依.json              # 用任务配置文件下载
  python bili_cli.py tasks/纱依.json --dry-run     # 预览，不下载
  python bili_cli.py tasks/纱依.json --count       # 只看视频数量
  python bili_cli.py --new-task                    # 交互式创建新任务
  python bili_cli.py --url "https://..." --save "文件夹名"  # 快速下载（自动识别）

支持模式 (自动识别):
  series       系列合集 — URL 含 /lists/ 或 type=series
  space_videos 主页视频 — URL 含 space.bilibili.com/.../video
  single_video 单个视频 — URL 含 /video/BV
  channel      频道系列 — URL 含 /channel/seriesdetail
"""

import json
import os
import platform
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse, parse_qs

# ─── 项目根目录 ──────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent
COOKIES_DIR = PROJECT_ROOT / "cookies"
IS_WINDOWS = platform.system() == "Windows"

# ─── 默认配置 ────────────────────────────────────────────
DEFAULT_CONFIG = {
    "download_type": "audio",
    "audio_format": "wav",
    "audio_quality": "0",
    "video_quality": "best",
    "output_template": "%(title)s.%(ext)s",
    "no_overwrites": True,
    "sleep_requests": 1,
    "sleep_interval": 3,
    "concurrent_fragments": 4,
    "retries": 10,
    "extractor_retries": 10,
    "fragment_retries": 10,
    "playlist_start": 1,
    "user_agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "referer": "https://www.bilibili.com/",
}

# ─── URL 模式定义 ────────────────────────────────────────
URL_PATTERNS = {
    "series": [
        r"/lists/\d+",                  # space.bilibili.com/UID/lists/123?type=series
        r"type=series",                 # ?type=series
    ],
    "channel": [
        r"/channel/seriesdetail",       # space.bilibili.com/UID/channel/seriesdetail?sid=123
        r"/channel/collectiondetail",   # space.bilibili.com/UID/channel/collectiondetail?sid=123
    ],
    "space_videos": [
        r"space\.bilibili\.com/\d+/video",   # 主页视频搜索
    ],
    "single_video": [
        r"/video/BV\w+",               # www.bilibili.com/video/BVxxx
        r"/video/av\d+",               # www.bilibili.com/video/av123
        r"^BV\w+$",                    # 纯 BV 号
    ],
}

MODE_LABELS = {
    "series":        "📂 系列合集",
    "channel":        "📺 频道系列",
    "space_videos":  "🔍 主页视频搜索",
    "single_video":  "🎬 单个视频",
    "unknown":       "❓ 未知类型",
}


def detect_mode(url: str) -> str:
    """自动识别 B站 URL 类型"""
    if not url:
        return "unknown"

    # 纯 BV 号
    if re.match(r"^BV[\w]+$", url.strip()):
        return "single_video"

    for mode, patterns in URL_PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, url, re.IGNORECASE):
                return mode

    # 包含 bilibili.com 但未识别
    if "bilibili.com" in url:
        return "space_videos"  # 保守处理为搜索模式

    return "unknown"


def extract_series_info(url: str) -> dict:
    """从 URL 提取系列信息"""
    info = {}

    # 提取 UID
    m = re.search(r"space\.bilibili\.com/(\d+)", url)
    if m:
        info["uid"] = m.group(1)

    # 提取 series/list ID
    m = re.search(r"/lists/(\d+)", url)
    if m:
        info["list_id"] = m.group(1)

    # 提取 channel sid
    m = re.search(r"sid=(\d+)", url)
    if m:
        info["sid"] = m.group(1)

    # 提取 BV 号
    m = re.search(r"/video/(BV[\w]+)", url)
    if m:
        info["bvid"] = m.group(1)

    return info


def load_config(path: str | Path) -> dict:
    """加载配置文件，合并默认值，自动识别模式"""
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    # 去掉注释字段
    cfg = {k: v for k, v in raw.items()
           if not k.startswith("//") and not k.startswith("_")}

    # 合并默认值
    for k, v in DEFAULT_CONFIG.items():
        if k not in cfg:
            cfg[k] = v

    # 自动识别 URL 模式
    url = cfg.get("url", "")
    detected = detect_mode(url)
    if "mode" not in cfg or cfg["mode"] == "auto":
        cfg["mode"] = detected
        print(f"[识别] {MODE_LABELS.get(detected, detected)}")

    # 提取系列信息
    info = extract_series_info(url)
    if info:
        cfg["_url_info"] = info

    return cfg


def resolve_path(cfg: dict, key_win: str, key_linux: str,
                 relative_base: Path = None) -> str:
    """根据操作系统解析路径"""
    if IS_WINDOWS:
        path = cfg.get(key_win, "")
    else:
        path = cfg.get(key_linux, "")

    if path and relative_base and not os.path.isabs(path):
        path = str((relative_base / path).resolve())
    return path


def build_cmd(cfg: dict, project_root: Path) -> list[str]:
    """根据配置构建 yt-dlp 命令"""
    cmd = ["yt-dlp"]

    # ── 认证 ──
    cookies = resolve_path(cfg, "cookies_file_win", "cookies_file_linux",
                            project_root)
    if cookies and Path(cookies).exists():
        cmd += ["--cookies", cookies]
        print(f"[认证] Cookies: {cookies}")
    else:
        print("[警告] 未找到Cookies文件，部分内容可能无法下载")

    # ── 请求头 ──
    cmd += [
        "--add-header",
        f"User-Agent: {cfg.get('user_agent', DEFAULT_CONFIG['user_agent'])}",
        "--add-header",
        f"Referer: {cfg.get('referer', DEFAULT_CONFIG['referer'])}",
    ]

    # ── 下载格式 ──
    mode = cfg.get("mode", "series")
    dl_type = cfg.get("download_type", "audio")

    if dl_type == "audio":
        cmd += ["-f", "bestaudio"]
        cmd += ["--extract-audio",
                "--audio-format", cfg.get("audio_format", "wav"),
                "--audio-quality", str(cfg.get("audio_quality", "0"))]
    else:
        quality = cfg.get("video_quality", "best")
        if quality == "best":
            cmd += ["-f", "bestvideo+bestaudio/best"]
        else:
            cmd += ["-f",
                    f"bestvideo[height<={quality}]+bestaudio/best[height<={quality}]"]
        # 单个视频不展开播放列表
        if mode == "single_video":
            cmd += ["--no-playlist"]

    # ── 输出路径 ──
    save_path = resolve_path(cfg, "save_path_win", "save_path_linux")
    if not save_path:
        print("[错误] 未设置保存路径 (save_path_win / save_path_linux)")
        sys.exit(1)
    Path(save_path).mkdir(parents=True, exist_ok=True)
    template = cfg.get("output_template", "%(title)s.%(ext)s")
    cmd += ["-o", str(Path(save_path) / template)]
    print(f"[输出] {save_path}")

    # ── 重试 / 限流 ──
    if cfg.get("no_overwrites", True):
        cmd += ["--no-overwrites"]
    cmd += [
        "--sleep-requests", str(cfg.get("sleep_requests", 1)),
        "--sleep-interval", str(cfg.get("sleep_interval", 3)),
        "--concurrent-fragments", str(cfg.get("concurrent_fragments", 4)),
        "--retries", str(cfg.get("retries", 10)),
        "--extractor-retries", str(cfg.get("extractor_retries", 10)),
        "--fragment-retries", str(cfg.get("fragment_retries", 10)),
    ]

    # ── 播放列表起点 ──
    start = cfg.get("playlist_start", 1)
    if start > 1:
        cmd += ["--playlist-start", str(start)]
        print(f"[续传] 从第 {start} 个开始")

    # ── URL ──
    url = cfg.get("url", "")
    if not url:
        print("[错误] 未设置下载链接 (url)")
        sys.exit(1)
    cmd.append(url)

    return cmd


def print_banner():
    print("""
╔══════════════════════════════════╗
║     B站视频/音频下载器 CLI       ║
║     bilibili-downloader          ║
╚══════════════════════════════════╝
""")


def count_videos(cfg: dict):
    """统计视频总数"""
    url = cfg.get("url", "")
    mode = cfg.get("mode", "series")
    cookies = resolve_path(cfg, "cookies_file_win", "cookies_file_linux",
                            PROJECT_ROOT)

    print(f"[统计] 获取视频列表...")
    print(f"  类型: {MODE_LABELS.get(mode, mode)}")
    print(f"  URL: {url}")

    ytdlp_cmd = ["yt-dlp", "--flat-playlist", "--print", "%(url)s"]
    if cookies and Path(cookies).exists():
        ytdlp_cmd += ["--cookies", cookies]
    ytdlp_cmd.append(url)

    result = subprocess.run(ytdlp_cmd, capture_output=True, text=True,
                            timeout=300)
    urls = [l for l in result.stdout.split("\n") if "/video/BV" in l]
    total = len(urls)

    print(f"  共 {total} 个视频")
    return total


def dry_run(cfg: dict):
    """预览下载命令但不执行"""
    cmd = build_cmd(cfg, PROJECT_ROOT)

    print(f"\n[预览] 类型: {MODE_LABELS.get(cfg.get('mode'), cfg.get('mode'))}")
    print(f"[预览] 格式: {cfg.get('download_type')} → {cfg.get('audio_format')}")
    print(f"\n将执行命令:\n")
    print(" \\\n  ".join(cmd))
    print()

    # 统计数量 (非单视频模式)
    if cfg.get("mode") != "single_video":
        count_videos(cfg)


def run_download(cfg: dict):
    """执行下载"""
    cmd = build_cmd(cfg, PROJECT_ROOT)
    mode = cfg.get("mode", "series")

    print(f"\n[下载] {MODE_LABELS.get(mode, mode)}")
    print(f"[格式] {cfg.get('download_type')} → {cfg.get('audio_format')}")
    print(f"[命令] {' '.join(cmd)}\n")
    print("=" * 60)

    result = subprocess.run(cmd)
    print(f"\n{'=' * 60}")
    if result.returncode == 0:
        print("[完成] 下载成功!")
    else:
        print(f"[结束] 返回码: {result.returncode}")


def interactive_new_task():
    """交互式创建新任务配置文件"""
    print("\n── 创建新下载任务 ──\n")

    print("请粘贴 B站链接（支持以下格式）:")
    print("  系列合集:  https://space.bilibili.com/UID/lists/ID?type=series")
    print("  频道系列:  https://space.bilibili.com/UID/channel/seriesdetail?sid=ID")
    print("  主页视频:  https://space.bilibili.com/UID/video?keyword=关键词")
    print("  单个视频:  https://www.bilibili.com/video/BVxxx/")
    print("  纯BV号:    BVxxxxxxxxxx")
    print()

    url = input("B站链接: ").strip()

    if not url:
        print("[取消] 未输入链接")
        return

    # 纯 BV 号补全
    if re.match(r"^BV[\w]+$", url):
        url = f"https://www.bilibili.com/video/{url}/"

    # 自动识别
    mode = detect_mode(url)
    info = extract_series_info(url)
    print(f"\n✅ 识别为: {MODE_LABELS.get(mode, mode)}")
    if info:
        for k, v in info.items():
            print(f"   {k}: {v}")

    # 任务名称
    if info.get("uid"):
        default_name = f"UP_{info['uid']}"
    else:
        default_name = "download"
    name = input(f"\n任务名称 (默认: {default_name}): ").strip() or default_name

    # 输出文件夹
    folder = input(f"输出文件夹名 (默认: {name}): ").strip() or name

    # 下载类型
    print("\n下载类型:")
    print("  1. 仅音频 WAV (推荐，无损)")
    print("  2. 仅音频 MP3 (节省空间)")
    print("  3. 仅音频 FLAC (无损压缩)")
    print("  4. 视频+音频")
    dl_choice = input("选择 (1-4, 默认1): ").strip() or "1"

    fmt_map = {"1": ("audio", "wav"), "2": ("audio", "mp3"),
               "3": ("audio", "flac"), "4": ("video+audio", "wav")}
    dl_type, audio_fmt = fmt_map.get(dl_choice, ("audio", "wav"))

    # 限流策略
    print("\n限流策略:")
    print("  1. 快速 (请求间隔1s，视频间隔3s) — 推荐")
    print("  2. 正常 (请求间隔3s，视频间隔5s)")
    print("  3. 保守 (请求间隔5s，视频间隔8s)")
    speed_choice = input("选择 (1-3, 默认1): ").strip() or "1"

    speed_map = {"1": (1, 3), "2": (3, 5), "3": (5, 8)}
    sleep_req, sleep_int = speed_map.get(speed_choice, (1, 3))

    # 构建配置
    config = {
        **DEFAULT_CONFIG,
        "name": f"{name} - B站直播回放" if mode == "series" else name,
        "url": url,
        "mode": mode,
        "save_path_win": (
            f"\\\\RS3621\\CompanyShare-Confidential"
            f"\\Persons\\jiangyichen\\videodownload\\{folder}"
        ),
        "save_path_linux": (
            f"/mnt/nas_RS3621_confidential/videodownload/{folder}"
        ),
        "download_type": dl_type,
        "audio_format": audio_fmt,
        "sleep_requests": sleep_req,
        "sleep_interval": sleep_int,
        "cookies_file_win": "cookies/bili_cookies_netscape.txt",
        "cookies_file_linux": "cookies/bili_cookies_netscape.txt",
        "created": date.today().isoformat(),
        "status": "new",
    }

    # 保存
    task_dir = PROJECT_ROOT / "tasks"
    task_dir.mkdir(exist_ok=True)
    safe_name = re.sub(r'[<>:"/\\|?*]', '_', name)
    task_path = task_dir / f"{safe_name}.json"

    with open(task_path, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)

    print(f"\n✅ 任务配置已保存: {task_path}")
    print(f"   预览:  python3 bili_cli.py tasks/{safe_name}.json --dry-run")
    print(f"   下载:  python3 bili_cli.py tasks/{safe_name}.json")
    return str(task_path)


def quick_download(url: str, folder: str, dl_type: str = "audio",
                   audio_fmt: str = "wav"):
    """快速下载：给定URL和文件夹名，自动生成临时配置并下载"""
    mode = detect_mode(url)
    print(f"[识别] {MODE_LABELS.get(mode, mode)}")

    config = {
        **DEFAULT_CONFIG,
        "name": folder,
        "url": url,
        "mode": mode,
        "save_path_win": (
            f"\\\\RS3621\\CompanyShare-Confidential"
            f"\\Persons\\jiangyichen\\videodownload\\{folder}"
        ),
        "save_path_linux": (
            f"/mnt/nas_RS3621_confidential/videodownload/{folder}"
        ),
        "download_type": dl_type,
        "audio_format": audio_fmt,
        "cookies_file_win": "cookies/bili_cookies_netscape.txt",
        "cookies_file_linux": "cookies/bili_cookies_netscape.txt",
        "created": date.today().isoformat(),
        "status": "quick",
    }
    run_download(config)


def main():
    print_banner()

    # ── 快速下载模式 ──
    if "--url" in sys.argv:
        try:
            url_idx = sys.argv.index("--url")
            url = sys.argv[url_idx + 1]
        except (ValueError, IndexError):
            print("[错误] --url 需要提供链接")
            return

        # 可选参数
        folder = "download"
        if "--save" in sys.argv:
            try:
                folder = sys.argv[sys.argv.index("--save") + 1]
            except IndexError:
                pass

        dl_type, audio_fmt = "audio", "wav"
        if "--mp3" in sys.argv:
            audio_fmt = "mp3"
        if "--flac" in sys.argv:
            audio_fmt = "flac"
        if "--video" in sys.argv:
            dl_type = "video+audio"

        quick_download(url, folder, dl_type, audio_fmt)
        return

    # ── 帮助 ──
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        print("用法:")
        print("  python3 bili_cli.py tasks/任务名.json              # 下载")
        print("  python3 bili_cli.py tasks/任务名.json --dry-run    # 预览")
        print("  python3 bili_cli.py tasks/任务名.json --count      # 统计")
        print("  python3 bili_cli.py --new-task                     # 创建任务")
        print("  python3 bili_cli.py --url \"链接\" --save 文件夹     # 快速下载")
        print("   可选: --mp3 / --flac / --video")
        print(f"\n项目目录: {PROJECT_ROOT}")
        print(f"任务目录: {PROJECT_ROOT / 'tasks'}")
        print(f"配置模板: {PROJECT_ROOT / 'default_config.json'}")
        print("\n支持自动识别的链接类型:")
        for mode, label in MODE_LABELS.items():
            if mode != "unknown":
                print(f"  {label}")
        return

    if sys.argv[1] == "--new-task":
        interactive_new_task()
        return

    # ── 从配置文件加载 ──
    config_path = sys.argv[1]
    if not os.path.exists(config_path):
        print(f"[错误] 配置文件不存在: {config_path}")
        sys.exit(1)

    cfg = load_config(config_path)
    print(f"[任务] {cfg.get('name', config_path)}")
    mode = cfg.get("mode", "unknown")
    print(f"[类型] {MODE_LABELS.get(mode, mode)}")

    if "--count" in sys.argv:
        count_videos(cfg)
    elif "--dry-run" in sys.argv:
        dry_run(cfg)
    else:
        run_download(cfg)


if __name__ == "__main__":
    main()
