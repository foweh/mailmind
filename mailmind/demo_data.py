"""演示数据：没配账号也能先把界面跑起来看效果。"""
import json
from datetime import date, datetime, timedelta

TODAY = date.today()


def _d(delta: int) -> str:
    return (TODAY + timedelta(days=delta)).isoformat()


DEMO = [
    dict(
        uid=101, from_name="校易班工作站", from_addr="yiban@jlnku.edu.cn",
        subject="关于开展2026年易班共建项目申报的通知",
        date=f"{_d(-1)} 09:12", days_ago=1,
        category="工作", importance=96, action="do", deadline=_d(4), amount=None,
        summary="易班共建申报材料 12月2日前交，先存草稿再确认提交",
        todos=["按往月模板补齐申报表", "附活动照片与数据截图", "12月1日前交副站长审核"],
        tags=["易班", "申报", "截止"],
        body="各学院易班工作站：本月共建项目申报材料请于12月2日17:00前提交至省级平台……",
    ),
    dict(
        uid=102, from_name="教务处", from_addr="jwc@jlnku.edu.cn",
        subject="2026-2027学年第一学期期末考试安排（正式）",
        date=f"{_d(-1)} 16:40", days_ago=1,
        category="通知", importance=93, action="do", deadline=_d(10), amount=None,
        summary="期末安排已发布，12月8日起开考，需核对本人科目时间",
        todos=["核对软件工程专业课表", "确认重修科目是否在列"],
        tags=["教务", "考试"],
        body="各学院：本学期期末考试自12月8日开始，具体科目场次见附件……",
    ),
    dict(
        uid=103, from_name="黄斌", from_addr="huangbin@jlnku.edu.cn",
        subject="回复：项目验收报告的两处问题",
        date=f"{_d(0)} 08:05", days_ago=0,
        category="私人", importance=86, action="reply", deadline=_d(2), amount=None,
        summary="导师指出了验收报告的两处问题，需要你回话并改",
        todos=["改事件图的时间线", "补文件地图那一节", "回邮件确认改完时间"],
        tags=["导师", "验收"],
        body="热合曼：报告整体可以。第一，事件图时间线对不上；第二，缺文件地图。改完发我。",
    ),
    dict(
        uid=104, from_name="支付宝", from_addr="service@mail.alipay.com",
        subject="花呗 11 月账单已出，应还 386.50 元",
        date=f"{_d(-2)} 07:30", days_ago=2,
        category="账单", importance=72, action="pay", deadline=_d(11), amount="386.50",
        summary="花呗本月要还 386.50，12月9日自动扣",
        todos=["确认余额够扣", "或提前手动还"],
        tags=["花呗", "自动扣款"],
        body="您的11月账单已生成，应还金额386.50元，还款日12月9日……",
    ),
    dict(
        uid=105, from_name="学院办公室", from_addr="dqxy@jlnku.edu.cn",
        subject="关于组织参加吉林省冰雪创意设计大赛的通知",
        date=f"{_d(-3)} 10:20", days_ago=3,
        category="通知", importance=88, action="do", deadline=_d(9), amount=None,
        summary="冰雪创意设计大赛开始报名，12月7日前交作品",
        todos=["确定参赛形式（个人/团队）", "准备作品说明与源文件"],
        tags=["竞赛", "冰雪"],
        body="各学院：吉林省冰雪创意设计大赛现开始征集作品，截止12月7日……",
    ),
    dict(
        uid=106, from_name="软件工程系", from_addr="se@jlnku.edu.cn",
        subject="数据结构重修班本周课程调整",
        date=f"{_d(-2)} 14:00", days_ago=2,
        category="课程", importance=64, action="read", deadline=_d(3), amount=None,
        summary="重修班本周改到周四晚 18:30，教室换 B305",
        todos=["周四晚 18:30 到 B305"],
        tags=["重修", "调课"],
        body="本周重修班课程调整至周四18:30，地点B305……",
    ),
    dict(
        uid=107, from_name="学工处", from_addr="xgc@jlnku.edu.cn",
        subject="2027年寒假返乡信息登记",
        date=f"{_d(-4)} 11:00", days_ago=4,
        category="通知", importance=78, action="do", deadline=_d(12), amount=None,
        summary="寒假返乡要登记，12月10日前填表",
        todos=["填返乡登记表", "确认车次信息"],
        tags=["寒假", "登记"],
        body="为做好寒假学生返乡工作，请于12月10日前完成信息登记……",
    ),
    dict(
        uid=108, from_name="京东", from_addr="no-reply@jd.com",
        subject="您的包裹已到达菜鸟驿站（取件码 6-3-2058）",
        date=f"{_d(0)} 10:32", days_ago=0,
        category="通知", importance=45, action="read", deadline=_d(2), amount=None,
        summary="快递到驿站了，取件码 6-3-2058",
        todos=["去驿站取件"],
        tags=["快递", "取件码"],
        body="您的包裹已存放至菜鸟驿站，取件码6-3-2058，请及时领取。",
    ),
    dict(
        uid=109, from_name="哔哩哔哩", from_addr="noreply@bilibili.com",
        subject="大会员将于 12月3日 自动续费 148 元",
        date=f"{_d(-1)} 20:00", days_ago=1,
        category="订阅", importance=38, action="read", deadline=_d(5), amount="148",
        summary="B站大会员 12 月 3 日自动续 148，不想续要提前关",
        todos=["不用就关掉自动续费"],
        tags=["续费", "订阅"],
        body="您的大会员将于12月3日自动续费148元……",
    ),
    dict(
        uid=110, from_name="GitHub", from_addr="noreply@github.com",
        subject="Your weekly digest: 3 pull requests, 12 commits",
        date=f"{_d(-3)} 03:00", days_ago=3,
        category="订阅", importance=30, action="skip", deadline=None, amount=None,
        summary="GitHub 周报，没什么非看不可的",
        todos=[], tags=["GitHub", "周报"],
        body="Here is your weekly digest of activity in repositories you watch...",
    ),
    dict(
        uid=111, from_name="校园兼职-小李", from_addr="zhaopin2026@qq.com",
        subject="【急招】学生兼职 日入300 只需手机操作",
        date=f"{_d(-2)} 22:14", days_ago=2,
        category="垃圾", importance=4, action="skip", deadline=None, amount=None,
        summary="可疑兼职广告，别点链接",
        todos=[], tags=["可疑", "兼职"],
        body="同学你好，日结300，只需手机操作，加微信了解……",
    ),
    dict(
        uid=112, from_name="中国移动", from_addr="10086@139.com",
        subject="话费余额提醒：当前余额 28.60 元",
        date=f"{_d(-5)} 09:00", days_ago=5,
        category="账单", importance=35, action="read", deadline=None, amount="28.60",
        summary="话费还剩 28.6，够用但不多了",
        todos=[], tags=["话费"],
        body="尊敬的客户，您当前话费余额28.60元……",
    ),
]


def seed(store) -> int:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    n = 0
    for m in DEMO:
        row = {
            "account": "demo", "folder": "INBOX", "uid": m["uid"],
            "msg_id": f"<demo-{m['uid']}@mailmind.local>",
            "from_name": m["from_name"], "from_addr": m["from_addr"],
            "to_addr": "me@example.com", "subject": m["subject"],
            "date": m["date"], "size": 12000 + m["uid"], "body_len": len(m["body"]),
            "category": m["category"], "importance": m["importance"],
            "action": m["action"], "deadline": m["deadline"], "amount": m["amount"],
            "summary": m["summary"], "todos": m["todos"], "tags": m["tags"],
            "status": "ok", "note": None, "model": "demo",
            "fetched_at": now, "analyzed_at": now,
        }
        store.upsert(row)
        store.save_state("demo", "INBOX", m["uid"], now)
        n += 1
    return n
