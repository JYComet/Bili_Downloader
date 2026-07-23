# B站视频/音频下载器 (bilibili-downloader)

基于 [yt-dlp](https://github.com/yt-dlp/yt-dlp) 的 B站（Bilibili）视频/音频批量下载工具，**专为直播回放系列下载优化**。

## 项目结构

```
bilibili-downloader/
├── README.md                  # 本文件
├── default_config.json        # 默认配置模板（所有参数说明）
├── bili_cli.py                # CLI 下载器主程序
├── bili_downloader.py         # GUI 版本（原有的 tkinter 界面）
│
├── cookies/                   # 🔐 Cookies 认证文件
│   └── bili_cookies_netscape.txt
│
├── tasks/                     # 📋 下载任务配置
│   ├── 纱依.json              #   示例：纱依直播回放 (244个, 323GB)
│   └── 弥雾.json              #   示例：弥雾直播回放
│
├── find/                      # 🔍 UP主系列查找工具
│   ├── find_series.py         #   查找UP主所有系列/合集
│   └── find_series_ytdlp.py   #   yt-dlp 诊断工具
│
└── utils/                     # 🛠 工具脚本
    ├── get_cookies.py         #   从浏览器提取 Cookies
    ├── calc_video_duration.py #   统计视频总时长
    └── diagnose_bilibili.py   #   连接诊断
```

## 快速开始

### 1. 安装依赖

```bash
pip install yt-dlp
```

### 2. 获取 Cookies（重要）

B站高清画质/音频需要登录。将浏览器 cookies 导出为 Netscape 格式放到 `cookies/` 目录：

**方法一：浏览器插件**
- Chrome/Edge 安装 "Get cookies.txt LOCALLY" 插件
- 访问 bilibili.com 并登录
- 点击插件导出 → 保存为 `cookies/bili_cookies_netscape.txt`

**方法二：使用自带工具**
```bash
python utils/get_cookies.py
```

### 3. 创建下载任务

**方法一：交互式创建（推荐，自动识别链接类型）**
```bash
python3 bili_cli.py --new-task
```
直接粘贴 B站链接，程序会自动识别是系列合集、频道、主页视频还是单视频。

**方法二：快速下载（无需配置文件）**
```bash
python3 bili_cli.py --url "https://space.bilibili.com/UID/lists/ID?type=series" --save 文件夹名

# 可选格式参数:
python3 bili_cli.py --url "..." --save 文件夹 --mp3    # MP3 格式
python3 bili_cli.py --url "..." --save 文件夹 --flac   # FLAC 格式
python3 bili_cli.py --url "..." --save 文件夹 --video  # 视频+音频
```

**方法三：手动创建配置**
```bash
cp default_config.json tasks/我的任务.json
# 编辑 tasks/我的任务.json，修改 url 和 save_path 即可（mode 会自动识别）
```

### 4. 开始下载

```bash
# 预览（查看会下载哪些内容，不实际下载）
python3 bili_cli.py tasks/弥雾.json --dry-run

# 统计视频数量
python3 bili_cli.py tasks/弥雾.json --count

# 正式下载
python3 bili_cli.py tasks/弥雾.json
```

## 🔗 自动识别链接类型

粘贴任意 B站链接，程序自动判断类型，**无需手动指定 mode**：

| 识别模式 | 链接特征 | 示例 |
|---------|---------|------|
| 📂 **系列合集** | 含 `/lists/` 或 `type=series` | `space.bilibili.com/UID/lists/ID?type=series` |
| 📺 **频道系列** | 含 `/channel/seriesdetail` | `space.bilibili.com/UID/channel/seriesdetail?sid=ID` |
| 🔍 **主页视频** | `space.bilibili.com/UID/video` | `space.bilibili.com/UID/video?keyword=直播回放` |
| 🎬 **单个视频** | 含 `/video/BV` 或纯 BV 号 | `www.bilibili.com/video/BVxxx/` 或 `BVxxx` |

## 配置文件说明

完整参数见 [default_config.json](default_config.json)，关键参数：

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `url` | B站链接 | 必填 |
| `mode` | 下载模式 | `series` |
| `download_type` | `audio` / `video` / `video+audio` | `audio` |
| `audio_format` | `wav` / `mp3` / `flac` / `aac` / `m4a` | `wav` |
| `save_path_linux` | Linux 保存路径 | 必填 |
| `save_path_win` | Windows 保存路径 | 必填 |
| `playlist_start` | 断点续传起始位置 | 1 |
| `sleep_requests` | 请求间隔(秒, 防墙) | 1 |
| `sleep_interval` | 视频间隔(秒, 防墙) | 3 |

## 断点续传

下载中断后，修改任务配置文件中的 `playlist_start` 为已下载数量+1：

```json
{
  "playlist_start": 31
}
```

或直接重新运行（`--no-overwrites` 会自动跳过已下载文件）。

## 常用操作

```bash
# 查看帮助
python bili_cli.py --help

# 查找某UP主的所有系列
cd find && python find_series.py <UP_UID>

# 统计某UP主直播回放总时长
python utils/calc_video_duration.py <任务配置文件>

# 诊断B站连接问题
python utils/diagnose_bilibili.py
```

## 速度优化

默认参数已针对 B站 优化：
- `sleep_requests: 1` — 请求间隔 1 秒（不会被墙）
- `sleep_interval: 3` — 视频间隔 3 秒
- `concurrent_fragments: 4` — 4 片段并发

每视频约 12-15 秒，有重试兜底。如遇 412/限流，可调大间隔。

## 文件格式与大小

| 格式 | 码率 | 1小时大小 | 适用 |
|------|------|-----------|------|
| WAV | 1411 kbps | ~620 MB | 无损存档 |
| FLAC | ~700 kbps | ~310 MB | 无损压缩 |
| MP3 320k | 320 kbps | ~140 MB | 通用播放 |
| AAC 256k | 256 kbps | ~115 MB | 苹果设备 |
| M4A | 原始流 | ~80 MB | 最小体积 |

> 💡 直播回放推荐 WAV 存档，日常使用可选 MP3 节省空间。

## 已完成任务

| 任务 | 系列ID | 文件数 | 大小 | 状态 |
|------|--------|--------|------|------|
| [纱依](tasks/纱依.json) | 2880355 | 244 | 323 GB | ✅ 完成 |
| [弥雾](tasks/弥雾.json) | 4130269 | 下载中 | - | 🔄 进行中 |

## 常见问题

**Q: 下载的视频没有声音/画质差？**
A: 检查 cookies 是否有效。未登录只能下载 480P 低清。

**Q: 出现 412 错误或请求被拒？**
A: 增加 `sleep_requests` 到 3-5 秒，`sleep_interval` 到 5-8 秒。

**Q: WAV 文件太大？**
A: 修改 `audio_format` 为 `mp3` 或 `flac`，可节省 50-90% 空间。

**Q: 如何更新 cookies？**
A: 登录过期后重新导出，覆盖 `cookies/bili_cookies_netscape.txt` 即可。
