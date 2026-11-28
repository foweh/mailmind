#!/usr/bin/env bash
# 卸载 MailMind：删程序、图标、自启、定时器；数据目录保留，问你要不要一起删。
set -uo pipefail
APP_DIR="${MAILMIND_HOME:-$HOME/.local/share/mailmind}"
say() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }

systemctl --user disable --now mailmind-scan.timer >/dev/null 2>&1 || true
rm -f "$HOME/.config/systemd/user/mailmind-scan.service" "$HOME/.config/systemd/user/mailmind-scan.timer"
systemctl --user daemon-reload >/dev/null 2>&1 || true
rm -f "$HOME/.local/share/applications/mailmind.desktop" "$HOME/.config/autostart/mailmind-widget.desktop"
rm -f "$HOME/.local/bin/mailmind" "$HOME/.local/bin/mailmind-desktop" "$HOME/.local/bin/mailmind-web"
say "图标、自启、定时器已清"

read -r -p "连数据库和摘要（$APP_DIR/data）一起删吗？[y/N] " yn
if [[ "${yn:-n}" == [yY]* ]]; then
  rm -rf "$APP_DIR"
  say "连数据一起删了"
else
  rm -rf "$APP_DIR/mailmind" "$APP_DIR/web" "$APP_DIR/scripts" "$APP_DIR/.venv"
  say "程序删了，data/ 和 .env 留着，想装回来重新跑 install.sh 即可"
fi
