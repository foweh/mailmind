# MailMind

用 GLM 把邮箱读成一份「今天要干嘛」的清单：只读收件箱，抽出**分类、紧急度、截止时间、金额、待办**，在 Linux 上跑服务，安卓手机浏览器直接看。

当前版本 **v1.0.9**，状态：**已跑通**（68 封真实邮件整理完成、0 失败）。

---

## 0. 一键安装（推荐）

```bash
tar xzf MailMind-*.tar.gz && cd MailMind-*/
bash install.sh
```

或解压后双击目录里的 **「安装 MailMind」** 图标（会开终端跑同一个脚本）。
脚本会：建虚拟环境 → 阿里云源装依赖 → 问你 QQ 地址/授权码/GLM Key → 装 `mailmind` / `mailmind-desktop` / `mailmind-web` 三个命令 → 建桌面图标 → 开机自启 → 3 小时随机延迟定时扫描。

装完先验证：

```bash
mailmind test-imap
mailmind check
mailmind scan --limit 20 --days 7 --dry-run
mailmind scan --limit 50 --days 7
mailmind-desktop      # 桌面浮窗
mailmind-web          # 手机网页
```

卸载：`bash ~/.local/share/mailmind/uninstall.sh`
依赖：Python ≥ 3.9；Qt 需要 `libgl1 libegl1 libxkbcommon0 libxcb-cursor0`。

---

## 1. 手动上手（不想用安装脚本）

```bash
cd mailmind
pip3 install -r requirements.txt          # 国内建议加 -i https://pypi.tuna.tsinghua.edu.cn/simple

cp .env.example .env                      # 填 GLM_API_KEY + 邮箱授权码
vim config.yaml                           # 填 accounts[0].user，enabled 改 true

python3 -m mailmind test-imap             # 先测邮箱通不通
python3 -m mailmind scan --limit 10       # 先小批量试 10 封
python3 -m mailmind serve                 # 起网页
```

先只跑 10 封看分类准不准，准了再去掉 `--limit` 全量跑。**默认是只读模式**：只读信、只写本地库，不移动、不删除、不回复你邮箱里的任何东西。

想先看界面长什么样、不想填任何凭据：

```bash
python3 -m mailmind demo && python3 -m mailmind serve
```

## 2. 手机上怎么用

服务绑在 `0.0.0.0`，启动时会打印可访问地址：

```
手机打开：http://192.168.x.x:8000   (同一 Wi-Fi)
```

安卓 14 的 Chrome 打开这个地址即可，页面按 390px 竖屏适配过。想更接近 App，浏览器菜单里「添加到主屏幕」就行（页面已带 web-app-capable 标记，全屏无地址栏）。

不想每次敲命令起服务，装成 systemd 常驻：

```bash
bash scripts/install_service.sh          # 会打印要你执行的 sudo 命令
```

## 3. 桌面浮窗（右上角常驻）

```bash
python3 -m mailmind.desktop          # 直接起来看
bash scripts/install_desktop.sh      # 装成开机自启 + 每 3 小时自动扫
```

浮窗就在屏幕右上角，半透明玻璃底，不占任务栏：

- 折叠态一行大字：`今天 N 封 · 昨天 M 封`，加一句「有效 X 封 · 推广/垃圾 Y 封」
- 下面露出**最该处理的那一条**（按截止时间排）
- 点标题栏展开成完整清单：按「今天 / 昨天」分组，每组再分**有效信息**和**推广与垃圾**
- 点任意一条 → 弹详情：完整主题、发件人、截止时间、金额、待办清单、标签
- 同一类同摘要的自动合并显示 `×N`，131 封 SSH 告警只占一行
- 自动刷新间隔是随机的 4~6 分钟，不会整点打点

浮窗只读 SQLite，不依赖 Web 服务，服务没开照样显示。

## 3.1 换肤（四套主题）

配色不是随手调的，是从 Color Hunt 的热门板 + 玻璃拟态常用盘里取，再压暗成适合夜里盯着的深色：

| 主题 | 感觉 | 主色 |
|---|---|---|
| `mist` 雾蓝 | 冷、干净，默认 | `#7dd3fc` / 蓝紫青三团光 |
| `celadon` 青瓷 | 低饱和莫兰迪，安静 | `#b8cfb3` / 墨绿底 |
| `orchid` 暮紫 | 霓虹玻璃，晚上最好看 | `#c78bff` / 紫粉 |
| `amber` 琥珀 | 暖调暗色，像老台灯 | `#f4ae52` / 焦糖橙 |

三处都能切，同一套色值（`mailmind/palette.py` 与 `web/style.css` 同名同色）：

```bash
# ① 改配置，网页和浮窗一起变
app:
  theme: orchid
# ② 只在浏览器里试
http://<主机>:8000/?theme=amber
# ③ 只让浮窗变
MAILMIND_THEME=celadon python3 -m mailmind.desktop
```

网页端记忆上次选的（`localStorage: mm-theme`），URL 带 `?theme=` 优先；都没选就听 `config.yaml` 的。

## 3.2 界面版本

- `web/index.html` —— 前端同学新设计的版本（已接真实接口：meta / digest / messages / scan），线上默认就是这版。
- `web/index-v1.html` —— 上一版（老界面），留作对照。
- `docs/frontend/*.proto.html` —— 前端交付的两份设计稿原件（内含示例数据，仅作参考，不接后端）。

## 3.3 单文件 H5（离线可看）

```bash
PYTHONPATH=. python3 scripts/build_h5.py     # 生成 MailMind-H5.html（约 54KB）
```

把库里当前的整理结果（摘要 + 全部邮件 + 分类 + 主题）打成一个自包含 HTML：

- 没有任何外部依赖，CSS、JS、SVG 图标、数据全部内联，`file://` 直接打开就能看，断网也行。
- 手机上打开就是一个 H5 应用：顶部四颗主题圆点随便换肤，摘要 / 邮件两页，点卡片从底部弹出详情。
- 只读快照：要更新数据就得在电脑上重新跑一次 `build_h5.py`；扫新邮件还是跑 `scan`。

## 4. 命令表

| 命令 | 干什么 |
|---|---|
| `python3 -m mailmind init` | 生成 `.env`、建库 |
| `python3 -m mailmind demo` | 灌 12 封演示邮件（不联网） |
| `python3 -m mailmind test-imap` | 测 IMAP 登录、列文件夹、数 INBOX |
| `python3 -m mailmind check` | 用一封假邮件测 GLM 通不通，输出抽取结果 |
| `python3 -m mailmind scan --limit N --days D --dry-run` | 扫描。`--dry-run` 只列会扫到哪些信，不调模型 |
| `python3 -m mailmind scan --archive` | 按分类把邮件移到对应文件夹（**会改邮箱**，默认关闭） |
| `python3 -m mailmind retry --limit 30` | 把失败（模型空返回/截断）的邮件重新喂一遍 |
| `python3 -m mailmind.desktop` | 起桌面浮窗（需图形界面） |
| `python3 -m mailmind digest --days 7` | 终端打摘要，同时存 `data/digest-*.md` |
| `python3 -m mailmind serve --port 8000` | 起 H5 |
| `python3 scripts/selfcheck.py` | 离线自检 7 项解析链路 |

`scan` 每次都从上次断点续跑，不需要额外参数。

## 4. 文件地图

```
mailmind/
├─ config.yaml                 账号 / 模型 / 分类 / 归档开关（唯一要改的地方）
├─ .env.example                GLM_API_KEY + 各邮箱授权码
├─ requirements.txt            flask / requests / PyYAML
├─ README.md                   本文件（覆盖式说明）
├─ 规划.md                     六步流程的规划与验收口径
├─ mailmind/
│  ├─ __main__.py              python3 -m mailmind 入口
│  ├─ cli.py                   7 个子命令
│  ├─ config.py                yaml + .env 加载，账号脱敏
│  ├─ imap_client.py           IMAP 只读读取（含 163 的 ID 命令、体积预判、MIME 正文抽取）
│  ├─ glm.py                   GLM 调用 + 限流退避 + 结构化抽取 + JSON 容错
│  ├─ pipeline.py              扫描流水线，每封落盘，可中断续跑
│  ├─ store.py                 SQLite：messages / scan_state
│  ├─ digest.py                摘要聚合（分 4 档 + 分类分布）
│  ├─ server.py                Flask 6 个接口 + 后台扫描线程
│  ├─ desktop.py               桌面浮窗（PySide6，自绘玻璃底，只读 SQLite）
│  ├─ palette.py               四套主题色 + 分类色，网页与浮窗共用
│  └─ demo_data.py             12 封演示邮件
├─ web/                        H5：index.html / style.css / app.js（无构建、无框架）
│  └─ icons/                   7 个分类线性图标（SVG），网页与浮窗共用
├─ scripts/
│  ├─ build_h5.py               生成单文件 H5
│  ├─ selfcheck.py             离线自检
│  ├─ install_service.sh       生成 systemd 单元（Web 服务）
│  └─ install_desktop.sh       装浮窗自启 + 每 3 小时随机延迟扫描
├─ data/                       mailmind.db（WAL）+ digest-*.md
└─ docs/                       界面预览图 + 四套主题对比图
```

## 5. 事件图

一封邮件的完整生命周期：

```
       ┌──────────── 每 1.5s 一封（免费档限流），每封处理完立刻写库 ────────────┐
       │                                                                      │
IMAP ──▶ 读断点 ──▶ 取头部 ──▶ 体积 > 1500KB ──▶ 跳过(记 skipped)
                    │                │
                    │                └─否─▶ 取正文(纯文本优先，HTML 去标签)
                    │                              │
                    │                              ├─ 命中「验证码」关键词 ──▶ 跳过
                    │                              │
                    │                              └─▶ 截断 1200 字 ──▶ GLM 抽取 JSON
                    │                                                        │
                    │                                     ┌──────────────────┤
                    │                                     │ 429/1302 ── 指数退避 5 次
                    │                                     │ 退避耗尽 ──▶ 存断点 → 优雅退出
                    │                                     ▼
                    └──────────────────────────────▶ SQLite 落盘 + 更新 last_uid
                                                              │
                                              archive.enabled ? ─▶ 移动邮件到分类文件夹
                                                              │
                                                              ▼
                                                    H5 /api/digest 按截止日排序
```

## 6. 几处刻意的取舍

- **默认只读**，写操作单独开关。邮箱是唯一副本，第一次接 AI 不该给它删除权。
- **每封落盘**。免费 GLM 额度和 QPS 都不宽裕，限流打断是常态而非异常；断了存断点，下次同一条命令接着跑，不重复调模型、不重复扣 token。
- **正文只送 1200 字**。邮件前 1200 字基本含了谁发、什么时候、要干嘛；表格和长附件描述对分类帮助不大，反而烧钱。
- **验证码类直接跳过**，不调模型。这类邮件一天十几封，送了纯浪费。
- **同主题折叠**：同发件人 + 同主题只分析第一封，`Re:` / `回复` / `转发` 开头的不折叠（同一串对话每封可能带新信息）。实测近 30 天 200 封里只有 81 个唯一主题，省 60% 调用。
- **发件人黑名单**：`scan.skip_senders` 里填关键词，命中就完全不进模型。监控告警这类一天几十封的塞进去。
- **节奏随机化**：两次请求间隔在 1.3~2.6 秒之间随机，每 15 封插一次 6~18 秒长停顿。匀速打点最容易正好撞进限流窗口，也不像人在一封封看。
- **失败自愈**：免费模型偶尔返回空内容或吐半截 JSON，解析失败会自动换一条更硬的要求重试一次；仍失败的进 `failed`，用 `retry` 命令补，不拖累整轮。
- **JSON 容错**：模型返回带 ```json 包围、尾逗号、category 写成"随便"、deadline 写成"明天"，一律收敛成合法值而不是整封失败。

## 7. 国内邮箱的坑（踩过才知道）

1. **授权码不是密码**。QQ：设置 → 账号 → POP3/IMAP 服务开启，生成授权码；163 同理。
2. **163/126 必须先发 IMAP ID**，否则 `SELECT INBOX` 返回 `Unsafe Login`。代码里已处理，`test-imap` 会告诉你到底卡在哪一步。
3. **QQ 邮箱首次同步很慢**，一封一封取头部会排队；`--limit 10` 就是为了让你先看到效果再决定全量。
4. **学校邮箱（Exchange）** 大概率没有开放 IMAP。这种情况先用第三条路：网页版手动导几封 `.eml`，或者让对方把通知转到你能读的邮箱。

## 8. 已知限制

- 只支持 IMAP，不支持 Gmail / Outlook 的 OAuth-only 模式（要 OAuth 得自己加 provider，不合适）。
- 不做附件解析。带大附件的邮件按体积跳过，记在 `skipped` 里可复查。
- 摘要按「邮件日期」窗口统计，不是「收到时间」。
- Flask 自带服务器够个人用，别直接暴露到公网；要外网访问请套 Nginx + Basic Auth 或走 tailscale。

## 9. 变更记录

**v1.0.9（2026-11-28）**
- 桌面详情窗接上真磨砂底：抓窗口背后桌面做三次降/升采样模糊，底色降到 54% 透明，和浮窗同一套玻璃。
- 详情窗位置记忆：你把它拖到哪，下次点邮件还开在那儿；没记录才退回「贴浮窗左边」。
- 去掉右上角 X：左上角一个向下箭头收起，点箭头或 Esc 都行。
- 详情窗高度按正文长短收紧，短邮件不再留一大片空白。

**v1.0.6（2026-11-28）**
- 加：`scripts/build_h5.py`，把整理结果打成单文件 H5（54KB，样式/JS/图标/数据全内联），手机离线可看。
- 加：H5 内置四套主题切换（圆点选择，localStorage 记忆）、搜索、分类筛选、底部详情弹层。
- 已发布为 doubao-html 网页，安卓手机可直接打开。

**v1.0.5（2026-11-28）**
- 换：分类 emoji 全部换成自绘 SVG 线性图标（`web/icons/*.svg`，7 个），走 `currentColor`，跟着主题和分类变色。
- 浮窗同步：`icon_pixmap()` 读同一份 SVG，运行时把 `currentColor` 替换成主题分类色，网页和浮窗图标完全一致。
- 定：默认主题 `mist`（用户选定）。

**v1.0.4（2026-11-28）**
- 加：四套主题（雾蓝 / 青瓷 / 暮紫 / 琥珀），`web/style.css` 全量重写为 CSS 变量 + `[data-theme]` 覆盖，不再散落硬编码色值。
- 加：`mailmind/palette.py`，桌面浮窗与网页共用同一套色值，浮窗跟着换肤（`MAILMIND_THEME` 可单独试）。
- 加：`config.yaml` 的 `app.theme`、`/api/meta` 返回 `theme`；网页支持 `?theme=` 与 `localStorage` 记忆。
- 修：青瓷原先整屏发灰，卡片补了绿色调；琥珀玻璃光过曝，光团透明度降到 0.42。

**v1.0.3（2026-11-28）**
- 修：邮件列表改按「要不要动手 → 截止紧迫度 → 重要度」排序，不再让促销邮件顶到最上面。
- 修：日期解析失败的兜底（原先留空串，导致这批邮件排序错乱）。
- 加：Web 列表与摘要都按「分类+摘要」合并同类，显示 ×N。
- 清理：演示数据与 30 天窗口外的旧邮件移出库，界面只反映真实收件箱。

**v1.0.2（2026-11-28）**
- 接上 GLM 免费档 `glm-4.5-flash`，关掉 thinking（开着会把 token 烧光导致空返回）。
- 新增桌面浮窗 `desktop.py`：右上角玻璃胶囊、开机自启、今天/昨天分档、有效/垃圾分流、点击看详情、同类合并 ×N。
- 新增 `retry` 命令：失败项重跑，实测 4/4 补齐。
- 新增随机节奏（间隔 1.3~2.6s 抖动 + 每 15 封长停顿）与随机刷新周期。
- 修：IMAP `SINCE` 日期截错一位导致扫全库（层把 2025 年的旧邮件也翻出来）；续跑时忽略天数窗口。

**v1.0.1（2026-11-28）**
- 接入真实 QQ 邮箱（2265455526@qq.com），IMAP 登录成功，INBOX 1079 封。
- 新增：同发件人同主题折叠去重、发件人黑名单 `scan.skip_senders`。
- 修：`--dry-run` 不再强制要求 GLM_API_KEY（只跑读取链路不该被模型 key 卡住）。
- 实测：近 30 天 200 封 → 81 个唯一主题，重复 119 封可折叠；正文解码无乱码（4 封抽查，中文正常）。

**v1.0.0（2026-11-28）**
- 新建：IMAP 只读读取、GLM 抽取、SQLite 断点、摘要聚合、H5 三页、演示数据、离线自检 7 项。
- 验收：`selfcheck.py` 7/7 通过；演示 12 封入库，摘要 4 档排序正确；`/api/meta`、`/api/messages`、`/api/digest` 均 200；手机 390×844 截图无溢出。
- 修：`email.message` 子模块未导入导致 `test-imap` 崩溃；`163` 账号名被 YAML 解析成整数；卡片分类色条未生效；顶栏在 390px 下文字压到统计块上；纯文本过短时误丢 HTML 正文。
