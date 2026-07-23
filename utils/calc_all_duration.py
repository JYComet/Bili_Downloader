import os
import subprocess
import sys
import time

BASE = r"\\RS3621\CompanyShare-Confidential\Persons\jiangyichen\videodownload"
EXTS = {'.flv', '.wav', '.aac', '.m4a', '.mp3', '.mp4', '.mkv', '.avi', '.mov', '.wmv', '.webm', '.ts', '.ogg', '.wma', '.flac', '.opus'}

def get_duration(filepath):
    try:
        p = subprocess.Popen(
            ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
             '-of', 'default=noprint_wrappers=1:nokey=1', filepath],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        out, err = p.communicate(timeout=60)
        if p.returncode == 0 and out.strip():
            return float(out.strip())
    except:
        pass
    return 0.0

def fmt(sec):
    h, m = divmod(int(sec), 3600)
    m, s = divmod(m, 60)
    return f"{h}时{m}分{s}秒"

start = time.time()
total = 0.0
count = 0
err = 0
stats = {}

for root, dirs, files in os.walk(BASE):
    for fn in files:
        ext = os.path.splitext(fn)[1].lower()
        if ext not in EXTS:
            continue
        fp = os.path.join(root, fn)
        count += 1
        d = get_duration(fp)
        if d > 0:
            total += d
            dn = os.path.basename(root)
            prev = stats.get(dn)
            if prev:
                prev[0] += 1; prev[1] += d
            else:
                stats[dn] = [1, d]
        else:
            err += 1
        if count % 1000 == 0:
            elapsed = time.time() - start
            print(f"  [{count}] {fmt(total)}  (耗时{int(elapsed)}秒)...", flush=True)

print(f"\n{'='*60}")
print(f"总文件数: {count}  成功: {count-err}  失败: {err}")
print(f"总时长: {fmt(total)}  ({total/3600:.2f} 小时)")
print(f"总耗时: {int(time.time()-start)} 秒")

print(f"\n各目录统计 (按时长排序, 前30):")
for dn, (n, d) in sorted(stats.items(), key=lambda x: -x[1][1])[:30]:
    print(f"  {dn}: {n}文件, {fmt(d)} ({d/3600:.1f}h)")
