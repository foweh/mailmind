#!/usr/bin/env bash
# 装桌面浮窗的开机自启 + 定时扫描。都是用户级，不需要 sudo。
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$(command -v python3)"
XDG="${XDG_CONFIG_HOME:-$HOME/.config}"

mkdir -p "$XDG/autostart" "$XDG/systemd/user"

cat > "$XDG/autostart/mailmind-widget.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=MailMind 浮窗
Comment=右上角显示昨天/今天收到的邮件
Exec=bash -c 'cd $ROOT && exec $PY -m mailmind.desktop'
Terminal=false
X-GNOME-Autostart-enabled=true
EOF

cat > "$XDG/systemd/user/mailmind-scan.service" <<EOF
[Unit]
Description=MailMind 定时扫描收件箱
After=network-online.target

[Service]
Type=oneshot
WorkingDirectory=$ROOT
ExecStart=$PY -m mailmind scan --days 30
TimeoutStartSec=3600
EOF

cat > "$XDG/systemd/user/mailmind-scan.timer" <<EOF
[Unit]
Description=MailMind 每 3 小时扫一次（带随机延迟，避开整点）

[Timer]
OnBootSec=3min
OnUnitActiveSec=3h
RandomizedDelaySec=12min
Persistent=true

[Install]
WantedBy=timers.target
EOF

echo "已写入："
echo "  $XDG/autostart/mailmind-widget.desktop"
echo "  $XDG/systemd/user/mailmind-scan.{service,timer}"
echo
echo "启用定时扫描："
echo "  systemctl --user daemon-reload"
echo "  systemctl --user enable --now mailmind-scan.timer"
echo "  systemctl --user list-timers | head -5"
echo
echo "浮窗现在就能试： python3 -m mailmind.desktop"
echo "如果浮窗不随登录启动，检查桌面是否支持 XDG autostart（GNOME/KDE/XFCE 默认都支持）。"
