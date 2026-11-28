"""命令行入口：python3 -m mailmind <命令>"""
import argparse
import socket
import sys
from datetime import datetime

from .config import ROOT, load_config
from .store import Store


def local_ips() -> list[str]:
    out = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        out.add(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if not ip.startswith("127."):
                out.add(ip)
    except Exception:
        pass
    return sorted(out)


def main(argv=None) -> int:
    cfg = load_config()
    ap = argparse.ArgumentParser(prog="mailmind", description="邮件关键信息整理器")
    ap.add_argument("command",
                    choices=["init", "demo", "scan", "retry", "serve", "digest", "test-imap", "check"],
                    help="init 初始化 / demo 灌演示数据 / scan 扫描 / serve 起网页 / "
                         "digest 打摘要 / test-imap 测邮箱连通 / check 测 GLM")
    ap.add_argument("--limit", type=int, default=None, help="本次最多处理多少封")
    ap.add_argument("--days", type=int, default=None, help="只回看最近多少天")
    ap.add_argument("--archive", action="store_true", help="同时按分类移动邮件（会改邮箱）")
    ap.add_argument("--dry-run", action="store_true", help="只读不调模型，看看会扫到哪些")
    ap.add_argument("--resume", action="store_true", help="从上次断点继续（默认就是续跑）")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--host", default=None)
    args = ap.parse_args(argv)

    store = Store(cfg.db_path).init()

    if args.command == "init":
        env = ROOT / ".env"
        if not env.exists():
            (ROOT / ".env").write_text("GLM_API_KEY=\nQQ_IMAP_PASS=\n", encoding="utf-8")
            print(f"已生成 {env}")
        print(f"库：{cfg.db_path}")
        print("下一步：填 .env（GLM_API_KEY + 邮箱授权码）→ config.yaml 里 enabled: true → "
              "python3 -m mailmind test-imap → python3 -m mailmind scan --limit 10")
        return 0

    if args.command == "demo":
        from .demo_data import seed
        n = seed(store)
        print(f"已灌入 {n} 封演示邮件。运行 python3 -m mailmind serve 看界面。")
        return 0

    if args.command == "scan":
        from .pipeline import scan
        try:
            rep = scan(cfg, store, limit=args.limit, days=args.days,
                       archive=True if args.archive else None, dry_run=args.dry_run)
        except SystemExit as e:
            print(e)
            return 2
        print("\n报告：入库 {ok} · 跳过 {skipped} · 失败 {failed} · 归档 {moved}".format(**rep))
        if rep.get("interrupted"):
            print("被限流打断，断点已存。等几分钟再跑一次同样的命令就会接着处理。")
        print(f"模型调用 {rep.get('llm_calls')} 次，失败 {rep.get('llm_failures')} 次")
        return 0

    if args.command == "retry":
        from .pipeline import retry_failed
        rep = retry_failed(cfg, store, limit=args.limit or 30)
        print(f"重试 {rep['total']} 封：补上 {rep['ok']}，仍失败 {rep['failed']}")
        return 0

    if args.command == "digest":
        from . import digest as d
        out = d.build(store, days=args.days or 7)
        print(out["markdown"])
        p = ROOT / "data" / f"digest-{datetime.now().strftime('%Y%m%d')}.md"
        p.write_text(out["markdown"], encoding="utf-8")
        print(f"\n已存 {p}")
        return 0

    if args.command == "test-imap":
        from .imap_client import ImapAccount, ImapError
        rc = 0
        for acc in cfg.accounts:
            if not acc.enabled:
                print(f"· {acc.name}: 未启用，跳过")
                continue
            print(f"· {acc.name} ({acc.display}) 连接 {acc.host}:{acc.port} …")
            try:
                with ImapAccount(acc) as im:
                    folders = im.list_folders()
                    print(f"  登录成功，共 {len(folders)} 个文件夹：{', '.join(folders[:8])}")
                    try:
                        n = im.select("INBOX")
                    except ImapError as e:
                        print(f"  但打不开 INBOX：{e}（163/126 常见，检查 IMAP 服务是否开启）")
                        rc = 1
                        continue
                    print(f"  INBOX 里有 {n} 封")
            except ImapError as e:
                print(f"  ✗ {e}")
                rc = 1
        return rc

    if args.command == "check":
        if not cfg.glm_key:
            print("缺 GLM_API_KEY，先写进 .env")
            return 2
        from .glm import GLMClient
        llm = GLMClient(cfg)
        try:
            res = llm.analyze({"from_name": "教务处", "from_addr": "jwc@test.edu",
                               "to": "me", "date": "2026-11-28",
                               "subject": "期末考试安排通知",
                               "body": "本学期期末考试自12月8日开始，请于12月1日前确认科目。"})
            print(f"模型 {llm.model} 通了：{res}")
            return 0
        except Exception as e:
            print(f"模型调用失败：{e}")
            return 1

    if args.command == "serve":
        from .server import create_app
        port = args.port or int(cfg.app.get("port", 8000))
        host = args.host or cfg.app.get("host", "0.0.0.0")
        app = create_app(cfg)
        print("=" * 46)
        print(f"  桌面打开：http://127.0.0.1:{port}")
        for ip in local_ips():
            print(f"  手机打开：http://{ip}:{port}   (同一 Wi-Fi)")
        print("=" * 46)
        app.run(host=host, port=port, debug=False, threaded=True)
        return 0

    return 1
