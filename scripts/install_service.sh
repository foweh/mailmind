#!/usr/bin/env bash
# 生成 systemd 单元，让 MailMind 开机自启。需要 sudo，脚本只打印命令不自动执行。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$(command -v python3)"
PORT="${PORT:-8000}"
UNIT_DIR="/etc/systemd/system"
UNIT="mailmind.service"

cat > "/tmp/$UNIT" <<EOF
[Unit]
Description=MailMind 邮件关键信息整理
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=$ROOT
ExecStart=$PY -m mailmind serve --port $PORT
Environment=PYTHONUNBUFFERED=1
Restart=on-failure
RestartSec=5
# 降低被 OOM 的概率，邮箱扫描是纯 IO + 单封 1200 字
MemoryMax=512M

[Install]
WantedBy=multi-user.target
EOF

echo "已生成 /tmp/$UNIT，执行以下命令安装："
echo
echo "  sudo cp /tmp/$UNIT $UNIT_DIR/$UNIT"
echo "  sudo systemctl daemon-reload"
echo "  sudo systemctl enable --now mailmind"
echo "  systemctl status mailmind --no-pager"
echo
echo "看日志： journalctl -u mailmind -f"
echo "注意：.env 里的 GLM_API_KEY 会被 systemd 读进环境，确保 $ROOT/.env 权限为 600："
echo "  chmod 600 $ROOT/.env"
