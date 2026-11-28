"""配置加载：config.yaml + .env + 环境变量覆盖。"""
import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


@dataclass
class Account:
    name: str
    host: str
    port: int = 993
    ssl: bool = True
    user: str = ""
    password_env: str = ""
    folders: list = field(default_factory=lambda: ["INBOX"])
    enabled: bool = False

    def __post_init__(self):
        self.name = str(self.name)
        self.user = str(self.user or "")
        self.password_env = str(self.password_env or "")
        self.host = str(self.host)
        self.folders = [str(f) for f in (self.folders or ["INBOX"])]

    @property
    def password(self) -> str:
        return os.environ.get(self.password_env, "")

    @property
    def display(self) -> str:
        """给前端看的脱敏地址。"""
        if not self.user:
            return f"{self.name}（未配置）"
        if "@" not in self.user:
            return self.user
        name, domain = self.user.split("@", 1)
        return f"{name[:2]}***@{domain}"


@dataclass
class Config:
    raw: dict

    @property
    def app(self) -> dict:
        return self.raw.get("app", {})

    @property
    def llm(self) -> dict:
        return self.raw.get("llm", {})

    @property
    def scan(self) -> dict:
        return self.raw.get("scan", {})

    @property
    def archive(self) -> dict:
        return self.raw.get("archive", {})

    @property
    def categories(self) -> list:
        return self.raw.get("categories") or ["通知", "账单", "课程", "工作", "订阅", "垃圾", "私人"]

    @property
    def accounts(self) -> list:
        return [Account(**a) for a in self.raw.get("accounts", [])]

    @property
    def db_path(self) -> Path:
        return ROOT / "data" / "mailmind.db"

    @property
    def web_dir(self) -> Path:
        return ROOT / "web"

    @property
    def glm_key(self) -> str:
        return os.environ.get("GLM_API_KEY", "").strip()


def load_config(path: Path | None = None) -> Config:
    load_dotenv(ROOT / ".env")
    p = path or (ROOT / "config.yaml")
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return Config(raw=raw)
