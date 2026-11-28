#!/usr/bin/env bash
# MailMind 一键安装：装到 ~/.local/share/mailmind，建虚拟环境，装桌面图标与开机自启。
# 用法：bash install.sh          交互填写邮箱授权码
#       bash install.sh --silent 不回话时用（先复制 .env.example，稍后自己填）
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="${MAILMIND_HOME:-$HOME/.local/share/mailmind}"
BIN_DIR="$HOME/.local/bin"
SILENT=0
[[ "${1:-}" == "--silent" ]] && SILENT=1

say() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m[!]\033[0m %s\n' "$*" >&2; exit 1; }

# ---------- 1. 检查环境 ----------
command -v python3 >/dev/null || die "没找到 python3，先装：sudo apt install -y python3 python3-venv python3-pip"
PYV=$(python3 -c 'import sys;print("%d.%d"%sys.version_info[:2])')
python3 - <<'PY' || die "Python 版本太低，需要 3.9 及以上（当前 $PYV）"
import sys
sys.exit(0 if sys.version_info >= (3, 9) else 1)
PY
say "Python $PYV OK"

if ! python3 -c 'import venv' 2>/dev/null; then
  die "缺少 venv 模块，先装：sudo apt install -y python3-venv"
fi

# ---------- 2. 铺文件 ----------
mkdir -p "$APP_DIR" "$BIN_DIR"
if [[ -f "$APP_DIR/.env" ]]; then
  cp -f "$APP_DIR/.env" "/tmp/mailmind.env.bak" && say "检测到已有 .env，先备份到 /tmp/mailmind.env.bak"
fi
rsync -a --delete-after \
  --exclude '.env' --exclude 'data' --exclude '.venv' --exclude '__pycache__' \
  "$HERE/" "$APP_DIR/" 2>/dev/null || {
    # 没有 rsync 时用 cp
    (cd "$HERE" && tar cf - --exclude='./.env' --exclude='./data' --exclude='./.venv' .) | (cd "$APP_DIR" && tar xf -)
  }
mkdir -p "$APP_DIR/data"
[[ -f "/tmp/mailmind.env.bak" ]] && mv -f "/tmp/mailmind.env.bak" "$APP_DIR/.env" || true
say "源码铺到 $APP_DIR"

# ---------- 3. 虚拟环境 + 依赖 ----------
if [[ ! -x "$APP_DIR/.venv/bin/python" ]]; then
  say "建虚拟环境…"
  python3 -m venv "$APP_DIR/.venv"
fi
PIP="$APP_DIR/.venv/bin/pip"
say "装依赖（走阿里云源，国内快）…"
"$PIP" install -q --upgrade pip
if ! "$PIP" install -q -i https://mirrors.aliyun.com/pypi/simple \
      --trusted-host mirrors.aliyun.com -r "$APP_DIR/requirements.txt"; then
  say "阿里云源失败，换官方源重试…"
  "$PIP" install -q -r "$APP_DIR/requirements.txt"
fi

if ! "$APP_DIR/.venv/bin/python" -c 'import PySide6.QtWidgets' 2>/dev/null; then
  say "PySide6 装上了但 Qt 起不来，缺系统库。请手动执行："
  echo "   sudo apt install -y libgl1 libegl1 libxkbcommon0 libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0"
fi

# ---------- 4. 填 .env ----------
ENVF="$APP_DIR/.env"
if [[ ! -f "$ENVF" ]]; then
  cp "$APP_DIR/.env.example" "$ENVF"
  chmod 600 "$ENVF"
  if [[ $SILENT -eq 0 && -t 0 ]]; then
    echo
    say "填一下账号信息（直接回车就跳过，之后手动改 $ENVF）"
    read -r -p "QQ 邮箱地址: " QQ_MAIL || true
    read -r -p "QQ 邮箱授权码（设置里生成的 16 位）: " QQ_PASS || true
    read -r -p "智谱 GLM API Key: " GLM_KEY || true
    [[ -n "${QQ_PASS:-}" ]] && sed -i "s|^QQ_IMAP_PASS=.*|QQ_IMAP_PASS=${QQ_PASS}|" "$ENVF"
    [[ -n "${GLM_KEY:-}" ]] && sed -i "s|^GLM_API_KEY=.*|GLM_API_KEY=${GLM_KEY}|" "$ENVF"
    if [[ -n "${QQ_MAIL:-}" ]]; then
      "$APP_DIR/.venv/bin/python" "$APP_DIR/scripts/set_account.py" "$QQ_MAIL" || true
    fi
  else
    say "没填信息，先放着。装完编辑 $ENVF 再启动。"
  fi
fi

# ---------- 5. 启动器 ----------
cat > "$BIN_DIR/mailmind-desktop" <<EOF
#!/usr/bin/env bash
cd "$APP_DIR"
exec "$APP_DIR/.venv/bin/python" -m mailmind.desktop "\$@"
EOF
cat > "$BIN_DIR/mailmind-web" <<EOF
#!/usr/bin/env bash
cd "$APP_DIR"
exec "$APP_DIR/.venv/bin/python" -m mailmind serve --port "\${1:-8000}"
EOF
cat > "$BIN_DIR/mailmind" <<EOF
#!/usr/bin/env bash
cd "$APP_DIR"
export PYTHONPATH="$APP_DIR"
exec "$APP_DIR/.venv/bin/python" -m mailmind "\$@"
EOF
chmod +x "$BIN_DIR/mailmind-desktop" "$BIN_DIR/mailmind-web" "$BIN_DIR/mailmind"
say "命令装好：mailmind / mailmind-desktop / mailmind-web（在 ~/.local/bin）"

# ---------- 6. 桌面图标 + 开机自启 ----------
APPS="$HOME/.local/share/applications"
AUTO="$HOME/.config/autostart"
mkdir -p "$APPS" "$AUTO"
cat > "$APPS/mailmind.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=MailMind 邮件整理
Comment=读邮箱、分有效与垃圾、桌面浮窗报数
Exec=$BIN_DIR/mailmind-desktop
Terminal=false
Categories=Office;Utility;
StartupNotify=false
EOF
cat > "$AUTO/mailmind-widget.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=MailMind 浮窗
Exec=$BIN_DIR/mailmind-desktop
Terminal=false
X-GNOME-Autostart-enabled=true
EOF
say "桌面图标和开机自启都写好了"

# ---------- 7. 定时扫描（systemd user timer） ----------
if command -v systemctl >/dev/null && systemctl --user status >/dev/null 2>&1; then
  SD="$HOME/.config/systemd/user"
  mkdir -p "$SD"
  cat > "$SD/mailmind-scan.service" <<EOF
[Unit]
Description=MailMind 扫描一次收件箱
[Service]
Type=oneshot
WorkingDirectory=$APP_DIR
Environment=PYTHONPATH=$APP_DIR
ExecStart=$APP_DIR/.venv/bin/python -m mailmind scan
EOF
  cat > "$SD/mailmind-scan.timer" <<EOF
[Unit]
Description=MailMind 每 3 小时扫一次（带随机延迟）
[Timer]
OnBootSec=15min
OnUnitActiveSec=3h
RandomizedDelaySec=25min
[Install]
WantedBy=timers.target
EOF
  systemctl --user daemon-reload || true
  systemctl --user enable --now mailmind-scan.timer >/dev/null 2>&1 && say "定时扫描已开启（每 3 小时 ± 25 分钟）" \
    || say "定时扫描没起来，可以稍后手动：systemctl --user enable --now mailmind-scan.timer"
fi

cat <<EOF

─────────────────────────────────────────────
装好了。下一步：

1. 确认账号信息
   nano $APP_DIR/.env        # QQ_IMAP_PASS 和 GLM_API_KEY 必须是真值

2. 先试连邮箱、试一次模型
   mailmind test-imap
   mailmind check

3. 抓一批邮件（第一次建议先空跑看看范围）
   mailmind scan --limit 20 --days 7 --dry-run
   mailmind scan --limit 50 --days 7

4. 起浮窗 / 手机网页
   mailmind-desktop
   mailmind-web            # 浏览器开 http://<本机IP>:8000

卸载：bash $APP_DIR/uninstall.sh
─────────────────────────────────────────────
EOF
