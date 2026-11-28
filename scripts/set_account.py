"""把 QQ 邮箱地址写进 config.yaml 并启用账号（安装时用）。"""
import re
import sys
from pathlib import Path

CFG = Path.home() / ".local/share/mailmind/config.yaml"

addr = sys.argv[1] if len(sys.argv) > 1 else ""
if not addr or "@" not in addr:
    print("地址不对，跳过")
    sys.exit(1)

s = CFG.read_text()
# 只动 qq 这一段里的 user 和 enabled
m = re.search(r"(\n  - name: qq\n)((?:.*\n)*?)(?=\n  - name:|\n\S|\Z)", s)
if not m:
    print("config.yaml 里没找到 qq 账号段")
    sys.exit(1)
block = m.group(2)
block = re.sub(r'    user: .*', f'    user: "{addr}"', block, count=1)
block = re.sub(r"    enabled: (true|false)", "    enabled: true", block, count=1)
s = s[:m.start(2)] + block + s[m.end(2):]
CFG.write_text(s)
print(f"config.yaml 已写入账号：{addr}")
