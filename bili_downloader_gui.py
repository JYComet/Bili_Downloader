"""
B站视频/音频下载器 (GUI)
支持: 单视频 / 多P视频 / 系列(playlist) 下载
"""
import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from dataclasses import dataclass, field, asdict
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

# ─── Config ──────────────────────────────────────────────────

CONFIG_PATH = Path.home() / ".bilibili_downloader_config.json"
DEFAULT_SAVE = r"\\RS3621\CompanyShare-Confidential\Persons\jiangyichen\videodownload"
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


@dataclass
class Config:
    download_type: str = "audio"         # audio / video / video+audio
    video_quality: str = "best"          # best / 1080 / 720 / 480 / 360
    audio_format: str = "wav"            # wav / mp3 / flac / aac / m4a
    audio_quality: str = "0"             # 0 (best) ~ 9
    save_path: str = DEFAULT_SAVE
    output_template: str = "%(title)s.%(ext)s"
    cookies_file: str = r"E:\Jioben\scripts\bilibili\cookies\bili_cookies_netscape.txt"
    username: str = ""
    password: str = ""
    playlist_start: int = 1
    no_overwrites: bool = True
    sleep_requests: int = 5
    sleep_interval: int = 8
    retries: int = 10
    extractor_retries: int = 10
    fragment_retries: int = 10
    user_agent: str = DEFAULT_UA
    referer: str = "https://www.bilibili.com/"

    def to_dict(self):
        d = asdict(self)
        d["version"] = 1
        return d

    @classmethod
    def from_dict(cls, d):
        d.pop("version", None)
        valid = {f.name for f in cls.__dataclass_fields__.values()}
        return cls(**{k: v for k, v in d.items() if k in valid})

    @classmethod
    def load(cls, path=None):
        path = Path(path or CONFIG_PATH)
        if path.exists():
            try:
                return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))
            except Exception:
                pass
        return cls()

    def save(self, path=None):
        path = Path(path or CONFIG_PATH)
        path.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


# ─── Download Worker ──────────────────────────────────────────

def _is_series_url(url: str) -> bool:
    return "/lists/" in url or "/series" in url or "type=series" in url


def _build_cmd(url: str, cfg: Config, output_dir: Path) -> list[str]:
    cmd = ["yt-dlp"]

    # auth
    if cfg.cookies_file and Path(cfg.cookies_file).exists():
        cmd += ["--cookies", cfg.cookies_file]
    elif cfg.username:
        cmd += ["-u", cfg.username, "-p", cfg.password]

    # headers
    cmd += [
        "--add-header", f"User-Agent: {cfg.user_agent}",
        "--add-header", f"Referer: {cfg.referer}",
    ]

    # format
    if cfg.download_type == "audio":
        cmd += ["-f", "bestaudio"]
        cmd += ["--extract-audio", "--audio-format", cfg.audio_format,
                "--audio-quality", cfg.audio_quality]
    else:
        h = cfg.video_quality
        if h == "best":
            cmd += ["-f", "bestvideo+bestaudio/best"]
        else:
            cmd += ["-f", f"bestvideo[height<={h}]+bestaudio/best[height<={h}]"]
        if cfg.download_type == "video" and not _is_series_url(url):
            cmd += ["--no-playlist"]

    # output
    cmd += ["-o", str(output_dir / cfg.output_template)]

    # retry / sleep
    if cfg.no_overwrites:
        cmd += ["--no-overwrites"]
    cmd += [
        "--sleep-requests", str(cfg.sleep_requests),
        "--sleep-interval", str(cfg.sleep_interval),
        "--retries", str(cfg.retries),
        "--extractor-retries", str(cfg.extractor_retries),
        "--fragment-retries", str(cfg.fragment_retries),
    ]

    # playlist
    if _is_series_url(url) and cfg.playlist_start > 1:
        cmd += ["--playlist-start", str(cfg.playlist_start)]

    cmd.append(url)
    return cmd


class DownloadWorker(threading.Thread):
    def __init__(self, urls: list[str], cfg: Config, outq: queue.Queue):
        super().__init__(daemon=True)
        self.urls = urls
        self.cfg = cfg
        self.outq = outq
        self._stop_event = threading.Event()
        self._proc: subprocess.Popen | None = None

    def stop(self):
        self._stop_event.set()
        if self._proc and self._proc.poll() is None:
            self._proc.kill()

    def run(self):
        out_dir = Path(self.cfg.save_path)
        out_dir.mkdir(parents=True, exist_ok=True)
        total = len(self.urls)
        for i, url in enumerate(self.urls):
            if self._stop_event.is_set():
                self.outq.put(("log", "[已停止]\n"))
                break
            self.outq.put(("log", f"\n{'='*60}\n[{i+1}/{total}] {url}\n{'='*60}\n"))
            try:
                cmd = _build_cmd(url, self.cfg, out_dir)
                self.outq.put(("log", f"$ {' '.join(cmd)}\n\n"))
                self._proc = subprocess.Popen(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace", bufsize=1,
                )
                for line in self._proc.stdout:
                    if self._stop_event.is_set():
                        self._proc.kill()
                        break
                    self.outq.put(("log", line))
                rc = self._proc.wait()
                self.outq.put(("log", f"\n--- 完成 (rc={rc}) ---\n"))
            except FileNotFoundError:
                self.outq.put(("log", "[ERROR] yt-dlp 未找到，请先安装: pip install yt-dlp\n"))
            except Exception as e:
                self.outq.put(("log", f"[ERROR] {e}\n"))
        self.outq.put(("done", 0))
        self._proc = None


# ─── UI Components ────────────────────────────────────────────

class URLFrame(ttk.LabelFrame):
    """URL 管理面板"""
    def __init__(self, parent):
        super().__init__(parent, text="下载列表", padding=5)
        self._build()

    def _build(self):
        list_frame = ttk.Frame(self)
        list_frame.pack(fill=tk.BOTH, expand=True)
        self.listbox = tk.Listbox(list_frame, selectmode=tk.EXTENDED,
                                  height=6, exportselection=False)
        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scrollbar.set)
        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, pady=(5, 0))
        ttk.Button(btn_frame, text="添加", command=self._add).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="删除选中", command=self._remove).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="清空", command=self._clear).pack(side=tk.LEFT, padx=2)

    def _add(self):
        dialog = tk.Toplevel(self)
        dialog.title("添加URL")
        dialog.geometry("600x300")
        dialog.transient(self)
        dialog.grab_set()
        lbl = ttk.Label(dialog, text="每行一个URL (支持: 单视频 / 多P视频 / 系列playlist):")
        lbl.pack(padx=10, pady=(10, 5))
        text = scrolledtext.ScrolledText(dialog, font=("Consolas", 10))
        text.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        text.focus_set()

        def ok():
            content = text.get("1.0", tk.END).strip()
            for line in content.splitlines():
                line = line.strip()
                if line and ("bilibili.com" in line or line.startswith("BV")):
                    if line.startswith("BV"):
                        line = f"https://www.bilibili.com/video/{line}/"
                    if line not in self.listbox.get(0, tk.END):
                        self.listbox.insert(tk.END, line)
            dialog.destroy()

        ttk.Button(dialog, text="确定", command=ok).pack(pady=(0, 10))
        dialog.bind("<Control-Return>", lambda e: ok())

    def _remove(self):
        for i in reversed(self.listbox.curselection()):
            self.listbox.delete(i)

    def _clear(self):
        self.listbox.delete(0, tk.END)

    def get_urls(self) -> list[str]:
        return list(self.listbox.get(0, tk.END))


class SettingsFrame(ttk.LabelFrame):
    """下载设置面板"""
    def __init__(self, parent, cfg: Config):
        super().__init__(parent, text="下载设置", padding=10)
        self.cfg = cfg
        self._build()
        self._bind_all()

    def _build(self):
        # Row 0 — download type
        ttk.Label(self, text="下载类型:").grid(row=0, column=0, sticky=tk.W, pady=2)
        self.dl_type = tk.StringVar(value=self.cfg.download_type)
        type_frame = ttk.Frame(self)
        type_frame.grid(row=0, column=1, columnspan=2, sticky=tk.W, pady=2)
        for val, label in [("audio", "仅音频"), ("video", "仅视频"), ("video+audio", "视频+音频")]:
            ttk.Radiobutton(type_frame, text=label, variable=self.dl_type,
                            value=val).pack(side=tk.LEFT, padx=5)

        # Row 1 — audio format
        ttk.Label(self, text="音频格式:").grid(row=1, column=0, sticky=tk.W, pady=2)
        self.audio_fmt = ttk.Combobox(self, values=["wav", "mp3", "flac", "aac", "m4a"],
                                      width=8, state="readonly")
        self.audio_fmt.set(self.cfg.audio_format)
        self.audio_fmt.grid(row=1, column=1, sticky=tk.W, pady=2)

        # Row 1b — audio quality
        ttk.Label(self, text="音频质量:").grid(row=1, column=2, sticky=tk.W, padx=(20, 0), pady=2)
        self.audio_q = ttk.Combobox(self, values=[str(i) for i in range(10)],
                                    width=4, state="readonly")
        self.audio_q.set(self.cfg.audio_quality)
        self.audio_q.grid(row=1, column=3, sticky=tk.W, pady=2)

        # Row 2 — video quality
        ttk.Label(self, text="视频画质:").grid(row=2, column=0, sticky=tk.W, pady=2)
        self.video_q = ttk.Combobox(self, values=["best", "1080", "720", "480", "360"],
                                    width=8, state="readonly")
        self.video_q.set(self.cfg.video_quality)
        self.video_q.grid(row=2, column=1, sticky=tk.W, pady=2)

        # Row 3 — output template
        ttk.Label(self, text="输出模板:").grid(row=3, column=0, sticky=tk.W, pady=2)
        self.template = ttk.Entry(self, width=50)
        self.template.insert(0, self.cfg.output_template)
        self.template.grid(row=3, column=1, columnspan=3, sticky=tk.EW, pady=2)

        # Row 4 — retries
        ttk.Label(self, text="重试次数:").grid(row=4, column=0, sticky=tk.W, pady=2)
        self.retries = ttk.Spinbox(self, from_=0, to=50, width=5)
        self.retries.set(str(self.cfg.retries))
        self.retries.grid(row=4, column=1, sticky=tk.W, pady=2)

        ttk.Label(self, text="提取器重试:").grid(row=4, column=2, sticky=tk.W, padx=(20, 0), pady=2)
        self.ext_retries = ttk.Spinbox(self, from_=0, to=50, width=5)
        self.ext_retries.set(str(self.cfg.extractor_retries))
        self.ext_retries.grid(row=4, column=3, sticky=tk.W, pady=2)

        # Row 5 — sleep
        ttk.Label(self, text="请求间隔(s):").grid(row=5, column=0, sticky=tk.W, pady=2)
        self.sleep_req = ttk.Spinbox(self, from_=0, to=60, width=5)
        self.sleep_req.set(str(self.cfg.sleep_requests))
        self.sleep_req.grid(row=5, column=1, sticky=tk.W, pady=2)

        ttk.Label(self, text="视频间隔(s):").grid(row=5, column=2, sticky=tk.W, padx=(20, 0), pady=2)
        self.sleep_int = ttk.Spinbox(self, from_=0, to=60, width=5)
        self.sleep_int.set(str(self.cfg.sleep_interval))
        self.sleep_int.grid(row=5, column=3, sticky=tk.W, pady=2)

        # Row 6 — playlist start
        ttk.Label(self, text="起始序号:").grid(row=6, column=0, sticky=tk.W, pady=2)
        self.pl_start = ttk.Spinbox(self, from_=1, to=9999, width=6)
        self.pl_start.set(str(self.cfg.playlist_start))
        self.pl_start.grid(row=6, column=1, sticky=tk.W, pady=2)

        # Row 7 — no overwrites
        self.no_overwrite = tk.BooleanVar(value=self.cfg.no_overwrites)
        ttk.Checkbutton(self, text="不覆盖已存在文件", variable=self.no_overwrite)\
            .grid(row=7, column=0, columnspan=2, sticky=tk.W, pady=5)

        self.columnconfigure(1, weight=1)

    def _bind_all(self):
        """绑定所有控件变更 → 自动保存配置"""
        def _save(*_):
            self._update_cfg()
            self.cfg.save()
        # tkinter variables
        self.dl_type.trace_add("write", _save)
        self.no_overwrite.trace_add("write", _save)
        # combobox
        self.audio_fmt.bind("<<ComboboxSelected>>", _save)
        self.audio_q.bind("<<ComboboxSelected>>", _save)
        self.video_q.bind("<<ComboboxSelected>>", _save)
        # spinbox
        for w in [self.retries, self.ext_retries, self.sleep_req, self.sleep_int,
                  self.pl_start]:
            w.bind("<FocusOut>", _save)
        self.template.bind("<FocusOut>", _save)

    def _update_cfg(self):
        self.cfg.download_type = self.dl_type.get()
        self.cfg.audio_format = self.audio_fmt.get()
        self.cfg.audio_quality = self.audio_q.get()
        self.cfg.video_quality = self.video_q.get()
        self.cfg.output_template = self.template.get()
        self.cfg.no_overwrites = self.no_overwrite.get()
        try:
            self.cfg.playlist_start = int(self.pl_start.get())
            self.cfg.retries = int(self.retries.get())
            self.cfg.extractor_retries = int(self.ext_retries.get())
            self.cfg.sleep_requests = int(self.sleep_req.get())
            self.cfg.sleep_interval = int(self.sleep_int.get())
        except ValueError:
            pass


class AuthFrame(ttk.LabelFrame):
    """认证面板"""
    def __init__(self, parent, cfg: Config):
        super().__init__(parent, text="认证", padding=10)
        self.cfg = cfg
        self._build()

    def _build(self):
        self.auth_method = tk.StringVar(value="cookies" if self.cfg.cookies_file else "userpass")

        # Row 0 — method
        ttk.Radiobutton(self, text="Cookies文件", variable=self.auth_method,
                        value="cookies", command=self._toggle)\
            .grid(row=0, column=0, sticky=tk.W)
        ttk.Radiobutton(self, text="用户名/密码", variable=self.auth_method,
                        value="userpass", command=self._toggle)\
            .grid(row=0, column=1, sticky=tk.W, padx=20)

        # Row 1 — cookies
        cookies_frame = ttk.Frame(self)
        cookies_frame.grid(row=1, column=0, columnspan=3, sticky=tk.EW, pady=5)
        self.cookies_entry = ttk.Entry(cookies_frame, width=60)
        self.cookies_entry.insert(0, self.cfg.cookies_file)
        self.cookies_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(cookies_frame, text="浏览", command=self._browse_cookies)\
            .pack(side=tk.RIGHT, padx=(5, 0))

        # Row 2-3 — user/pass
        ttk.Label(self, text="用户名:").grid(row=2, column=0, sticky=tk.W, pady=2)
        self.user_entry = ttk.Entry(self, width=30)
        self.user_entry.insert(0, self.cfg.username)
        self.user_entry.grid(row=2, column=1, columnspan=2, sticky=tk.W, pady=2)

        ttk.Label(self, text="密码:").grid(row=3, column=0, sticky=tk.W, pady=2)
        self.pass_entry = ttk.Entry(self, width=30, show="*")
        self.pass_entry.insert(0, self.cfg.password)
        self.pass_entry.grid(row=3, column=1, columnspan=2, sticky=tk.W, pady=2)

        # Row 4 — test
        self.test_btn = ttk.Button(self, text="测试认证", command=self._test_auth)
        self.test_btn.grid(row=4, column=0, columnspan=3, pady=10)

        self._toggle()

    def _toggle(self):
        state = tk.NORMAL if self.auth_method.get() == "cookies" else tk.DISABLED
        self.cookies_entry.configure(state=state)
        state = tk.NORMAL if self.auth_method.get() == "userpass" else tk.DISABLED
        self.user_entry.configure(state=state)
        self.pass_entry.configure(state=state)

    def _browse_cookies(self):
        path = filedialog.askopenfilename(
            title="选择Cookies文件",
            filetypes=[("Netscape Cookies", "*.txt"), ("All Files", "*.*")],
        )
        if path:
            self.cookies_entry.delete(0, tk.END)
            self.cookies_entry.insert(0, path)

    def _test_auth(self):
        test_url = "https://www.bilibili.com/video/BV1GJ411x7h7/"
        if self.auth_method.get() == "cookies":
            cf = self.cookies_entry.get()
            if not cf or not Path(cf).exists():
                messagebox.showerror("错误", "Cookies文件不存在")
                return
            cmd = ["yt-dlp", "--cookies", cf, "--dump-json",
                   "--playlist-items", "1", test_url]
        else:
            u, p = self.user_entry.get(), self.pass_entry.get()
            if not u:
                messagebox.showerror("错误", "请输入用户名")
                return
            cmd = ["yt-dlp", "-u", u, "-p", p, "--dump-json",
                   "--playlist-items", "1", test_url]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if r.returncode == 0:
                messagebox.showinfo("成功", "认证有效!")
            else:
                messagebox.showerror("失败", f"认证失败\n{r.stderr[:300] if r.stderr else r.stdout[:300]}")
        except subprocess.TimeoutExpired:
            messagebox.showerror("超时", "认证测试超时 (30s)")
        except Exception as e:
            messagebox.showerror("错误", str(e))

    def update_config(self, cfg: Config):
        cfg.cookies_file = self.cookies_entry.get() if self.auth_method.get() == "cookies" else ""
        cfg.username = self.user_entry.get() if self.auth_method.get() == "userpass" else ""
        cfg.password = self.pass_entry.get() if self.auth_method.get() == "userpass" else ""


class ProgressFrame(ttk.LabelFrame):
    """进度日志面板"""
    def __init__(self, parent):
        super().__init__(parent, text="下载日志", padding=5)
        self._build()
        self._line_count = 0
        self._max_lines = 800

    def _build(self):
        self.log = scrolledtext.ScrolledText(
            self, wrap=tk.NONE, state=tk.DISABLED,
            font=("Consolas", 9), bg="#1e1e1e", fg="#d4d4d4",
            insertbackground="#d4d4d4",
        )
        self.log.pack(fill=tk.BOTH, expand=True)

    def append(self, text: str):
        self.log.configure(state=tk.NORMAL)
        self.log.insert(tk.END, text)
        self._line_count += text.count("\n")
        if self._line_count > self._max_lines:
            # truncate head
            excess = self._line_count - self._max_lines
            self.log.delete("1.0", f"1.0 + {excess} lines")
            self._line_count -= excess
        self.log.see(tk.END)
        self.log.configure(state=tk.DISABLED)

    def clear(self):
        self.log.configure(state=tk.NORMAL)
        self.log.delete("1.0", tk.END)
        self._line_count = 0
        self.log.configure(state=tk.DISABLED)


# ─── Main App ─────────────────────────────────────────────────

class BiliDownloaderApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg = Config.load()
        self.cfg.save()  # ensure default config file exists
        self.queue: queue.Queue = queue.Queue()
        self.worker: DownloadWorker | None = None
        self._build_ui()
        self._load_state()
        self._poll_queue()

    def _build_ui(self):
        self.root.title("B站下载器")
        self.root.geometry("900x700")
        self.root.minsize(800, 600)

        style = ttk.Style()
        style.theme_use("clam")

        # ── Menu ──
        menubar = tk.Menu(self.root)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="导入配置...", command=self._import_config)
        file_menu.add_command(label="导出配置...", command=self._export_config)
        file_menu.add_separator()
        file_menu.add_command(label="退出", command=self._on_close)
        menubar.add_cascade(label="文件", menu=file_menu)

        dl_menu = tk.Menu(menubar, tearoff=0)
        dl_menu.add_command(label="开始下载", command=self.start_download)
        dl_menu.add_command(label="停止下载", command=self.stop_download)
        menubar.add_cascade(label="下载", menu=dl_menu)
        self.root.config(menu=menubar)

        # ── Notebook ──
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Tab 1: Download
        tab1 = ttk.Frame(notebook)
        notebook.add(tab1, text="下载")
        self.url_frame = URLFrame(tab1)
        self.url_frame.pack(fill=tk.X, padx=5, pady=(5, 0))

        # save path row
        path_frame = ttk.Frame(tab1)
        path_frame.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(path_frame, text="保存路径:").pack(side=tk.LEFT)
        self.save_path_entry = ttk.Entry(path_frame, width=80)
        self.save_path_entry.insert(0, self.cfg.save_path)
        self.save_path_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.save_path_entry.bind("<FocusOut>", self._on_save_path_change)
        ttk.Button(path_frame, text="浏览", command=self._browse_save_path)\
            .pack(side=tk.RIGHT)

        self.progress_frame = ProgressFrame(tab1)
        self.progress_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=(0, 5))

        # control row
        ctrl_frame = ttk.Frame(tab1)
        ctrl_frame.pack(fill=tk.X, padx=5, pady=(0, 5))
        self.start_btn = ttk.Button(ctrl_frame, text="开始下载", command=self.start_download)
        self.start_btn.pack(side=tk.LEFT, padx=2)
        self.stop_btn = ttk.Button(ctrl_frame, text="停止", command=self.stop_download,
                                   state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=2)
        ttk.Button(ctrl_frame, text="打开保存目录",
                   command=lambda: os.startfile(self.cfg.save_path))\
            .pack(side=tk.RIGHT)
        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(ctrl_frame, textvariable=self.status_var).pack(side=tk.RIGHT, padx=10)

        # Tab 2: Settings
        tab2 = ttk.Frame(notebook)
        notebook.add(tab2, text="设置")
        self.settings_frame = SettingsFrame(tab2, self.cfg)
        self.settings_frame.pack(fill=tk.X, padx=5, pady=5)

        # Tab 3: Auth
        tab3 = ttk.Frame(notebook)
        notebook.add(tab3, text="认证")
        self.auth_frame = AuthFrame(tab3, self.cfg)
        self.auth_frame.pack(fill=tk.X, padx=5, pady=5)

        # ── Status bar ──
        self.status_bar = ttk.Label(self.root, text="就绪", relief=tk.SUNKEN, anchor=tk.W)
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ── State persistence ──

    def _load_state(self):
        """从配置加载UI初始状态"""
        pass  # UI已从cfg初始化

    def _sync_config_from_ui(self):
        self.settings_frame._update_cfg()
        self.auth_frame.update_config(self.cfg)
        self.cfg.save_path = self.save_path_entry.get()
        self.cfg.save()

    def _on_save_path_change(self, *_):
        p = self.save_path_entry.get()
        if p != self.cfg.save_path:
            self.cfg.save_path = p
            self.cfg.save()

    # ── Config import/export ──

    def _import_config(self):
        path = filedialog.askopenfilename(
            title="导入配置", filetypes=[("JSON", "*.json"), ("All Files", "*.*")])
        if path:
            try:
                self.cfg = Config.load(path)
                self.cfg.save()  # also save as default
                messagebox.showinfo("成功", f"配置已导入: {path}\n\n请重启应用以完全应用设置。")
            except Exception as e:
                messagebox.showerror("错误", f"导入失败: {e}")

    def _export_config(self):
        path = filedialog.asksaveasfilename(
            title="导出配置", defaultextension=".json",
            filetypes=[("JSON", "*.json")])
        if path:
            self._sync_config_from_ui()
            self.cfg.save(path)
            messagebox.showinfo("成功", f"配置已导出: {path}")

    # ── Browse ──

    def _browse_save_path(self):
        d = filedialog.askdirectory(title="选择保存目录", initialdir=self.cfg.save_path)
        if d:
            self.save_path_entry.delete(0, tk.END)
            self.save_path_entry.insert(0, d)
            self.cfg.save_path = d
            self.cfg.save()

    # ── Download control ──

    def start_download(self):
        urls = self.url_frame.get_urls()
        if not urls:
            messagebox.showwarning("提示", "请先添加下载链接")
            return
        self._sync_config_from_ui()
        if not Path(self.cfg.save_path).exists():
            try:
                Path(self.cfg.save_path).mkdir(parents=True)
            except Exception:
                messagebox.showerror("错误", f"无法创建保存目录:\n{self.cfg.save_path}")
                return

        self.progress_frame.clear()
        self.progress_frame.append(f"保存路径: {self.cfg.save_path}\n")
        self.progress_frame.append(f"下载类型: {self.cfg.download_type}\n")
        if self.cfg.download_type == "audio":
            self.progress_frame.append(f"音频格式: {self.cfg.audio_format} (质量:{self.cfg.audio_quality})\n")
        else:
            self.progress_frame.append(f"视频画质: {self.cfg.video_quality}\n")
        self.progress_frame.append(f"共 {len(urls)} 个链接\n")

        self.worker = DownloadWorker(urls, self.cfg, self.queue)
        self.worker.start()

        self.start_btn.configure(state=tk.DISABLED)
        self.stop_btn.configure(state=tk.NORMAL)
        self.status_var.set("下载中...")
        self.status_bar.configure(text="下载中...")

    def stop_download(self):
        if self.worker and self.worker.is_alive():
            self.worker.stop()
            self.progress_frame.append("\n[用户停止]\n")
        self.start_btn.configure(state=tk.NORMAL)
        self.stop_btn.configure(state=tk.DISABLED)
        self.status_var.set("已停止")
        self.status_bar.configure(text="就绪")

    def _poll_queue(self):
        try:
            while True:
                msg_type, data = self.queue.get_nowait()
                if msg_type == "log":
                    self.progress_frame.append(data)
                elif msg_type == "done":
                    self.start_btn.configure(state=tk.NORMAL)
                    self.stop_btn.configure(state=tk.DISABLED)
                    self.status_var.set("完成")
                    self.status_bar.configure(text="就绪")
                    self.progress_frame.append("\n===== 全部下载完成 =====\n")
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _on_close(self):
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno("确认", "下载正在进行中，确定退出吗?"):
                return
            self.worker.stop()
        self._sync_config_from_ui()
        self.root.destroy()


# ─── Entry Point ──────────────────────────────────────────────

def main():
    root = tk.Tk()
    BiliDownloaderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
