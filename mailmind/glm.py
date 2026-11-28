"""GLM 调用：限流退避 + 结构化抽取 + 失败可中断。

免费额度就是慢且会被限，所以这里三件事必须做：
1) 请求之间强制最小间隔；2) 429/1302 指数退避带抖动；3) 重试耗尽抛 RateLimited，
   由上层保存断点后优雅退出，下一次 --resume 从原来那封继续。
"""
import json
import random
import re
import time
from typing import Any

import requests

RATE_LIMIT_CODES = {1113, 1302, 1303, 1305, 429}


class RateLimited(Exception):
    """重试用尽（多半是分钟/日额度打满）。触发后应保存断点并停下。"""


class LLMError(Exception):
    pass


SYSTEM_PROMPT = """你是邮件信息整理助手，服务对象是中国的大学生。你的任务是读一封邮件，抽取对人有用的关键信息。

只输出一个 JSON 对象，不要解释、不要 markdown 代码块。字段与取值：
{
  "category": "通知|账单|课程|工作|订阅|垃圾|私人",
  "importance": 0-100 的整数（要人今天处理算 80+，纯通知 40，垃圾 5）,
  "action": "reply|do|pay|read|skip"（reply=需要回复；do=需要动手办；pay=需要付钱；read=只需知道；skip=不用管）,
  "deadline": "YYYY-MM-DD" 或 null（邮件里明确提到的时间/截止日期，没有就 null）,
  "amount": "金额数字字符串" 或 null（只填真实金额，不要推测）,
  "summary": "不超过 28 个汉字的一句话，说清这封邮件要你干嘛",
  "todos": ["具体待办，最多 3 条，没有就空数组"],
  "tags": ["2-4 个短标签，如 易班、奖学金、快递"]
}

判断要求：
- 学校/教务/学院发的正式通知，category 用「通知」；涉及申报、材料、截止时间的，action 用 do。
- 账单、缴费、发票、自动扣款用「账单」，action 用 pay，金额能确认就填 amount。
- 营销、订阅推送、活动推广用「订阅」；明确是诈骗/钓鱼/陌生群发用「垃圾」，action 用 skip。
- 私人往来（同学、老师、家人直接写给你的信）用「私人」，需要你回话的 action 用 reply。
- 拿不准就选「通知」，importance 给 50，不要编造截止日期和金额。
"""


class GLMClient:
    def __init__(self, cfg):
        self.cfg = cfg
        self.key = cfg.glm_key
        llm = cfg.llm
        self.base_url = str(llm.get("base_url", "https://open.bigmodel.cn/api/paas/v4")).rstrip("/")
        self.model = llm.get("model", "glm-4.5-flash")
        self.max_tokens = int(llm.get("max_tokens", 1024))
        self.thinking = llm.get("thinking", "disabled")
        self.temperature = float(llm.get("temperature", 0.2))
        self.timeout = int(llm.get("timeout", 60))
        self.min_interval = float(llm.get("min_interval_sec", 1.5))
        self.max_retries = int(llm.get("max_retries", 5))
        self.body_chars = int(llm.get("body_chars", 1200))
        self.skip_keywords = [str(k).lower() for k in (llm.get("skip_keywords") or [])]
        self.categories = cfg.categories
        self.jitter = llm.get("jitter", [0.85, 1.75])
        self.long_pause_every = int(llm.get("long_pause_every", 15))
        self._last_call = 0.0
        self._in_row = 0
        self.calls = 0
        self.failures = 0

    # ---- 底层请求 -------------------------------------------------------
    def _wait_interval(self) -> None:
        """固定间隔的机器特征太明显，也更容易正好踩在限流窗口上。
        这里把间隔做成 0.85~1.75 倍的随机，并且每 15 封插一次 6~18 秒的长停顿，
        节奏像人手动一封封看，而不是匀速打点。"""
        lo, hi = (self.jitter + [0.85, 1.75])[:2] if isinstance(self.jitter, (list, tuple)) else (0.85, 1.75)
        target = self.min_interval * random.uniform(float(lo), float(hi))
        gap = time.monotonic() - self._last_call
        if gap < target:
            time.sleep(target - gap)
        self._last_call = time.monotonic()

        self._in_row += 1
        if self.long_pause_every and self._in_row % self.long_pause_every == 0:
            rest = random.uniform(6, 18)
            print(f"  [喘息] 连续 {self._in_row} 封，停 {rest:.1f}s")
            time.sleep(rest)

    def _post(self, payload: dict) -> str:
        headers = {
            "Authorization": f"Bearer {self.key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": random.choice([
                "python-requests/2.31.0",
                "MailMind/1.0.0 (mail triage; linux)",
                "python-requests/2.32.3",
            ]),
        }
        resp = requests.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=self.timeout,
        )
        if resp.status_code != 200:
            body = resp.text[:300]
            code = None
            try:
                code = int(json.loads(resp.text).get("error", {}).get("code") or 0)
            except Exception:
                pass
            if resp.status_code == 429 or code in RATE_LIMIT_CODES:
                raise _Retryable(f"HTTP {resp.status_code} 限流: {body}")
            if resp.status_code >= 500:
                raise _Retryable(f"HTTP {resp.status_code} 服务端: {body}")
            raise LLMError(f"HTTP {resp.status_code}: {body}")

        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise LLMError(f"响应没有 choices: {str(data)[:300]}")
        content = (choices[0].get("message") or {}).get("content") or ""
        if not content.strip():
            raise LLMError("模型返回空内容")
        return content

    def _call_with_retry(self, payload: dict) -> str:
        last = ""
        for attempt in range(self.max_retries):
            self._wait_interval()
            try:
                out = self._post(payload)
                self.calls += 1
                return out
            except _Retryable as e:
                last = str(e)
                self.failures += 1
                wait = min(2 ** attempt + random.uniform(0, 1.2), 60)
                print(f"  [退避] 第 {attempt + 1}/{self.max_retries} 次失败，{wait:.1f}s 后重试 · {last[:120]}")
                time.sleep(wait)
            except LLMError as e:
                self.failures += 1
                raise
        raise RateLimited(f"重试 {self.max_retries} 次仍失败，保存断点后停下：{last[:160]}")

    # ---- 业务：分析一封邮件 ---------------------------------------------
    def should_skip(self, subject: str, body: str) -> bool:
        text = f"{subject}\n{body[:300]}".lower()
        return any(k in text for k in self.skip_keywords)

    def analyze(self, mail: dict) -> dict[str, Any]:
        body = (mail.get("body") or "")[: self.body_chars]
        user = (
            f"发件人：{mail.get('from_name') or ''} <{mail.get('from_addr') or ''}>\n"
            f"收件人：{mail.get('to') or ''}\n"
            f"日期：{mail.get('date') or ''}\n"
            f"主题：{mail.get('subject') or '(无主题)'}\n"
            f"正文片段：\n{body}\n"
        )
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user},
            ],
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
        }
        if str(self.model).startswith("glm-4.5"):
            payload["thinking"] = {"type": self.thinking}

        raw = self._call_with_retry(payload)
        try:
            return self._parse(raw)
        except LLMError:
            # 免费模型偶尔吐半截 JSON 或被截断，换一条更硬的要求重试一次
            retry = dict(payload)
            retry["max_tokens"] = max(self.max_tokens, 1600)
            retry["messages"] = payload["messages"] + [
                {"role": "assistant", "content": raw[:300]},
                {"role": "user", "content": "上面的输出不是合法 JSON（可能是被截断）。重新输出一个完整的 JSON 对象，"
                                        "只输出 JSON，不要任何解释、不要代码块标记。"},
            ]
            return self._parse(self._call_with_retry(retry))

    def _parse(self, text: str) -> dict[str, Any]:
        obj = _extract_json(text)
        if obj is None:
            raise LLMError(f"无法解析 JSON: {text[:200]}")
        cats = self.categories
        category = str(obj.get("category") or "通知").strip()
        if category not in cats:
            category = "通知" if category not in cats else category
        action = str(obj.get("action") or "read").strip()
        if action not in {"reply", "do", "pay", "read", "skip"}:
            action = "read"
        try:
            importance = int(obj.get("importance", 50))
        except Exception:
            importance = 50
        importance = max(0, min(100, importance))

        deadline = obj.get("deadline")
        if not isinstance(deadline, str) or not re.match(r"^\d{4}-\d{2}-\d{2}$", deadline or ""):
            deadline = None

        amount = obj.get("amount")
        amount = str(amount).strip() if amount not in (None, "", "null") else None

        summary = str(obj.get("summary") or "").strip()[:40]
        todos = obj.get("todos") if isinstance(obj.get("todos"), list) else []
        tags = obj.get("tags") if isinstance(obj.get("tags"), list) else []

        return {
            "category": category,
            "importance": importance,
            "action": action,
            "deadline": deadline,
            "amount": amount,
            "summary": summary,
            "todos": [str(t)[:60] for t in todos[:3]],
            "tags": [str(t)[:12] for t in tags[:4]],
        }


class _Retryable(Exception):
    pass


def _extract_json(text: str):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except Exception:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    chunk = text[start : end + 1]
    chunk = re.sub(r",\s*([}\]])", r"\1", chunk)  # 去尾逗号
    try:
        return json.loads(chunk)
    except Exception:
        return None
