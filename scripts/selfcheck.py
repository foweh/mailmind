"""离线自检：不连网、不连邮箱，验证解析链路没坏。python3 scripts/selfcheck.py"""
import sys
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mailmind.config import load_config
from mailmind.glm import GLMClient, _extract_json
from mailmind.imap_client import extract_text

CFG = load_config()


def t_body():
    msg = MIMEMultipart("alternative")
    msg["Subject"] = "测试"
    msg.attach(MIMEText("这是纯文本正文，包含截止日期 2026-12-02。", "plain", "utf-8"))
    msg.attach(MIMEText("<p>HTML <b>正文</b></p>", "html", "utf-8"))
    text = extract_text(msg)
    assert "截止日期" in text, text
    print("✓ 正文抽取（优先 text/plain）")


def t_html_only():
    msg = MIMEMultipart("alternative")
    msg.attach(MIMEText("<div>只有 <b>HTML</b><script>x=1</script></div>", "html", "utf-8"))
    text = extract_text(msg)
    assert "HTML" in text and "<" not in text and "x=1" not in text, text
    print("✓ HTML 去标签 / 去脚本")


def t_json():
    client = GLMClient(CFG)
    fenced = '```json\n{"category":"通知","importance":88,"action":"do","deadline":"2026-12-02",' \
             '"amount":null,"summary":"申报材料 12月2日前交","todos":["补齐表格"],"tags":["易班"],}\n```'
    res = client._parse(fenced)
    assert res["category"] == "通知" and res["action"] == "do"
    assert res["deadline"] == "2026-12-02" and res["todos"] == ["补齐表格"]
    print("✓ 模型 JSON 容错解析（代码块 + 尾逗号）")


def t_json_bad():
    client = GLMClient(CFG)
    res = client._parse('{"category":"随便","action":"flying","deadline":"明天","importance":999}')
    assert res["category"] == "通知" and res["action"] == "read"
    assert res["deadline"] is None and res["importance"] == 100
    print("✓ 非法取值被收敛而不报错")


def t_skip():
    client = GLMClient(CFG)
    assert client.should_skip("验证码 1234", "") is True
    assert client.should_skip("期末考试安排", "正文") is False
    print("✓ 验证码类跳过规则")


def t_extract():
    assert _extract_json("前置说明 {\"a\":1} 后置") == {"a": 1}
    print("✓ 从夹杂文本中抠 JSON")


def t_store():
    from mailmind.store import Store
    import tempfile, os
    p = Path(tempfile.mkdtemp()) / "t.db"
    s = Store(p).init()
    s.upsert({"account": "x", "folder": "INBOX", "uid": 1, "status": "ok",
              "category": "通知", "importance": 80, "action": "do",
              "deadline": "2026-12-01", "summary": "测试", "todos": ["a"], "tags": ["b"],
              "date": "2026-11-28 10:00"})
    rows = s.query(days=7)
    assert len(rows) == 1 and rows[0]["todos"] == ["a"]
    s.save_state("x", "INBOX", 1, "now")
    assert s.get_state("x", "INBOX") == 1
    print("✓ SQLite 写入 / 查询 / 断点")


if __name__ == "__main__":
    for fn in (t_body, t_html_only, t_json, t_json_bad, t_skip, t_extract, t_store):
        fn()
    print("\n全部通过")
