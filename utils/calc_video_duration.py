import os
import sys
import subprocess
import json

# Set UTF-8 for stdout
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
else:
    sys.stdout = open(sys.stdout.fileno(), mode='w', encoding='utf-8', buffering=1)

BASE_DIR = r"\\RS3621\CompanyShare-Confidential\Persons\jiangyichen\videodownload\妖精管理局官方录播"
VIDEO_EXTS = {'.flv', '.mp4', '.mkv', '.avi', '.mov', '.wmv', '.webm', '.ts', '.m4v', '.f4v'}

def get_duration(filepath):
    try:
        proc = subprocess.Popen(
            ['ffprobe', '-v', 'quiet', '-print_format', 'json', '-show_format', filepath],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        stdout, stderr = proc.communicate(timeout=120)
        if proc.returncode != 0:
            return None
        text = stdout.decode('utf-8', errors='replace')
        data = json.loads(text)
        dur = data.get('format', {}).get('duration')
        if dur:
            return float(dur)
        return None
    except Exception:
        return None

def fmt(sec):
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    return f"{h}时{m}分{s}秒"

print(f"Scanning: {BASE_DIR}")
print("-" * 60)

total = 0.0
count = 0
err = 0
dir_stats = {}

for root, dirs, files in os.walk(BASE_DIR):
    for fname in files:
        ext = os.path.splitext(fname)[1].lower()
        if ext not in VIDEO_EXTS:
            continue

        fpath = os.path.join(root, fname)
        count += 1

        dur = get_duration(fpath)
        if dur is not None and dur > 0:
            total += dur
            rel = os.path.relpath(root, BASE_DIR)
            parts = rel.split(os.sep)
            dirname = parts[0] if parts[0] != '.' else '(root)'
            prev_cnt, prev_dur = dir_stats.get(dirname, (0, 0.0))
            dir_stats[dirname] = (prev_cnt + 1, prev_dur + dur)
        else:
            err += 1

        if count % 200 == 0:
            print(f"  Processed {count} files (total: {fmt(total)})...", flush=True)

print()
print("=" * 60)
print("Stats by streamer (sorted by duration):")
print("=" * 60)
for d, (cnt, dur) in sorted(dir_stats.items(), key=lambda x: x[1][1], reverse=True):
    print(f"  {d}: {cnt} files, {fmt(dur)} ({dur/3600:.2f} hr)")

print()
print("=" * 60)
print(f"Total video files: {count}")
print(f"Successfully parsed: {count - err}")
print(f"Failed: {err}")
print(f"Total duration: {fmt(total)}")
print(f"  Exact: {total:.2f} sec = {total/3600:.4f} hours")
print("=" * 60)
