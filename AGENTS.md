# AGENTS.md — AI 开发指引

## 项目简介

**培训机构课程管理系统**，由三部分组成：

| 子项目 | 目录 | 技术栈 | 状态 |
|---|---|---|---|
| **桌面版** | `codes/desktop/` | Python 3.13 + PySide6 + openpyxl + JSON | v0.4 冻结，**逐步退役** |
| **后端** | `codes/server/` | Python 3.11+ + FastAPI + SQLModel + SQLite | 开发中 |
| **前端（Web 验证版）** | `codes/web/` | Vue 3 + Vite + Vue Router + Pinia | 开发中 |

**主线**：课程管理系统（`jiaowu.palmsugar.cn`）。桌面版最终只保留「算课时 + 导考勤表」。

> 🧭 **前端的路怎么走**：先做普通 **Web 版**把产品流程验证通，再上 **uniapp** 出 H5 + 微信小程序。
> Web 版的定位是**一次性流程原型**，验证通过后由 uniapp 重做、Web 冻结归档（跟桌面版 exe 一样的处理思路）。
> 所以 Web 版里**逻辑归 `api/` 和 `stores/`，视图只做渲染**——将来重写视图是体力活，不是重写系统。
> uniapp 的目录归属（原地替换 `codes/web/` 还是另起 `codes/uniapp/`）**待定**。

> 📖 **动手前先读** `docs/实施计划.md` —— 目录结构、表结构 DDL、接口签名、分期计划都在那里。

---

## 文件夹结构

| 文件夹 | 用途 |
|---|---|
| `codes/desktop/` | 桌面版源码（唯一代码目录） |
| `codes/server/` | FastAPI 后端 |
| `codes/web/` | Web 前端（Vue 3 + Vite，流程验证版） |
| `docs/` | 产品文档、PRD、需求迭代记录、关键决策文档 |
| `assets/design/` | 设计素材、UI 参考图、效果图 |
| `assets/bug/` | 测试报错截图 |
| `assets/reference/` | 参考图、灵感收集、竞品截图 |
| `notes/` | 学习笔记，开发中踩过的坑和技术方案记录 |

### 三个独立虚拟环境

| 子项目 | 环境 | 说明 |
|---|---|---|
| `codes/desktop/` | **全局 Python 3.13** | 没有 venv，`build.bat` 直接调全局 `python`。已装的：PySide6 6.11 / openpyxl / PyInstaller 6.20 |
| `codes/server/` | `codes/server/.venv` | FastAPI 系 |
| `codes/web/` | npm 管理 | Node 24 / npm 11 |

> ⚠️ 桌面版和后端依赖**互相冲突**（PySide6 vs FastAPI）。桌面版走全局 Python，
> 所以**后端千万不要 `pip install` 到全局**，一律进 `codes/server/.venv`。

---

## ⚠️ 硬性约束

| 约束 | 说明 |
|---|---|
| **保留桌面版 exe** | `codes/desktop/dist/` 下的历史 exe **一个都不能删**，必须保留到**网页版和小程序上线且用户确认稳定**为止。用户每月靠它给领导交报表 |
| **不覆盖历史 exe** | 打包新版本用不同 `--name`（如 `SalaryCounter-v0.4`），与历史版本共存 |
| **`dist/` 里的用户数据** | `records.json`、`梁筱_工资结算表.xlsx` 是真实生产数据，不是测试文件 |
| **brand 主色** | `#a9c5b3`，所有 palmsugar 系列项目通用 |
| **机构名是「沐晨」不是「慕晨」** | 沐（三点水）。曾把 `app_name` 写成「慕晨」，`/api/health` 一直返回错的。词库/输入法默认给「慕」，**要手动选「沐」** |
| **git push 现在直连（不需要 VPN）** | **2026-11-28 实测**：直连 GitHub 通（`curl` 回 200），已把全局 `http.proxy` / `https.proxy` 清掉 —— 原来配的 `127.0.0.1:23333`、`7897` 早没人监听了，`git push` 一直报 `Could not connect to server` 就是它俩在捣乱。⚠️ 以后**先试直连**；真要挂代理再 `git config --global http.proxy http://127.0.0.1:<端口>`，**配之前先 `netstat -ano \| grep LISTENING \| grep 127.0.0.1` 确认端口在听** —— 端口跟着 VPN 客户端走，别照抄旧值。开着代理时偶尔断（`Recv failure`），重试即可，别改别的配置 |
| **文档要同步** | 改完代码同步更新 PRD / 开发日志 / 实施计划 |
| **发版照手册** | 每次发版按 `docs/发版操作手册.md` 从上到下复制粘贴：确认代码已推 → 后端 `pull` + 重启 → 前端 `build` + 上传 → 验证。**不要每次临时拼命令**；有迁移脚本时**先迁移再重启** |
| **别用 PowerShell 的 `-replace` / `Set-Content` 改源码** | 2026-11-25 试过一次：PowerShell 5.1 的 `Get-Content` 按 GBK 读 UTF-8，中文全变乱码、行尾也一起翻掉，四个 `.vue` 被写坏。改文件一律用编辑器工具（Edit / Write）；确实要批量替换就先 `git status` 确认能回滚，别在带用户手改的文件上试 |

---

## 桌面版规则（`codes/desktop/`）

### 架构分层（严格遵循）

```
codes/desktop/
  main.py              # 入口，组装各模块
  models.py            # 纯数据类（dataclass），不依赖 PySide6 / openpyxl
  config.py            # 班级费率等可配置常量
  storage.py           # JSON 读写，依赖 models
  excel_exporter.py    # openpyxl 导出逻辑
  ui/
    main_window.py     # PySide6 主窗口
    rate_dialog.py     # 费率管理弹窗
```

- `models.py` 是纯净层，只能使用 Python 标准库 + `config.py`
- `excel_exporter.py` 只依赖 openpyxl 和 models
- `ui/` 负责所有 PySide6 相关代码
- 新功能从 `main_window.py` 的 signal 连线开始，经过数据层，到输出层

### 构建打包

双击 `codes/desktop/build.bat`，或：

```bash
cd codes/desktop
python -m PyInstaller --onefile --windowed --name SalaryCounter-vX.X main.py
```

产物在 `codes/desktop/dist/`。CI 见 `.github/workflows/build.yml`（推 `v*` tag 触发多平台打包 + Release）。

详见 `notes/pyinstaller-packaging.md`。

---

## 后端规则（`codes/server/`）

> 完整设计见 `docs/实施计划.md` 第二、三节。

```
codes/server/
  app/
    main.py          # FastAPI 实例 + 路由挂载 + CORS
    db.py            # engine / session（含 WAL + 外键 PRAGMA）
    models.py        # 【全部 SQLModel 表定义】唯一真相源
    schemas.py       # 请求/响应 Pydantic 模型
    core/            # config / security(bcrypt+JWT) / deps(鉴权) / class_rules / time_rules
    routers/         # 按模块拆分的路由
    services/        # 业务逻辑（★ 扣课时事务、课时余额、payroll.py 计薪）
    exporters/       # salary_excel.py：从 desktop/excel_exporter.py 移植，逐单元格一致
  scripts/           # init_db / init_superadmin / 导入历史数据
  tests/
```

### 关键规则

- **费率必须快照**：`lessons.rate` 在排课时抄一份班级费率。**绝不**实时 JOIN `classes.rate` 算工资——改一次费率会篡改历史工资表
- **学生余额不存字段**：一律由 `hour_transactions` 求和算出。涉及钱，必须可追溯
- **扣课时只走一个入口**：`services/lessons.py` 的完成课程事务，靠 `uq_consume_once` 唯一索引保幂等。**考勤与「完成上课」是同一个动作**（`POST /lessons/{id}/complete` 必带 `content`，收可选 `items`），一次事务里写考勤 + 扣课时 + 记内容 + 改状态
- **还没到的课不能做考勤**（用户 2026-10-29 定的，**所有人**都拦，管理员也一样）：`lesson_date > 今天` 的课「完成上课」直接 **400**「还没到上课那天」。人还没上课，点名、扣课时都是凭空记账；**要改时间走「申请改期」**（管理员走 `PATCH`），那条路不受影响。⚠️ 只有 `complete` 被拦，**事后改考勤**（`/attendance`，只对已完成的课）不按日期拦——否则规则上线前就已完成的历史数据会被锁死
- **「今天」一律用 `core/time_rules.today_cn()`，不许 `date.today()`**：服务器是 UTC，中国时间 00:00~08:00 直接取会得到**昨天**，那段时间里今天/明天的课全判错，而白天又正常——最难查的那类 bug。中国没有夏令时，所以用固定 `timedelta(hours=8)`，不用 `ZoneInfo`（Windows 开发机没 tzdata 会直接抛）
- **谁被扣课时看班型，不看单个学生的出勤**（用户 2026-10-05 定的口径，**2026-10-07 把 1对2 也归进第一档**，都**推翻了原来「三种状态都扣」那版**）：
  - **1对1 / 1对2 → 只有「出勤」才扣**。学生自己买的课时，上几次扣几次；人没来这节课就没上，收钱没道理
  - **其他班型 → 开课就扣全员**，请假缺勤照样扣。小班课时是整班一起走的，请假也占着时段和老师
  - 规则本体在 `core/class_rules.PER_STUDENT_HOURS_TYPES`（`charges_only_present()` 读它），按 `class_type` 判（**不是**按班级名前缀）
  - ⚠️ 「其他」包含认不出的自定义类型：宁可多收，不能漏收
  - ⚠️ 这是**扣钱**的规则，改之前先问用户，别照着「看起来更合理」去推
- **1对2 的考勤必须整班一致**（用户 2026-11-25 定，**覆盖**上一档里「1对2 按人算」那半句）：两个人一起上的课，一个人来一个人没来这节课根本不存在。`assert_attendance_uniform()`（`services/lessons.py`）在**完成上课**和**事后改考勤**两条路上都拦 **400**。规则本体是 `class_rules.UNIFORM_ATTENDANCE_TYPES` / `requires_uniform_attendance()`。⚠️ **必须拦在后端**：只改 UI 的话，直接调接口或以后 uniapp 走同一条路，照样能造出「一个来一个没来」的账
- **考勤名单按「现在在册」算，不看入班日期**（用户 2026-11-26 定，起因 `bug_012`）：唯一口径是
  `services/lessons._roster_filter()` = `left_on IS NULL`（现在还在班）**或**
  `joined_on <= 上课日 < left_on`（上课那天在册）。根子：库里 `joined_on` 是「点加入那天」，
  不是真实入班日 —— 拿它单独筛名单，先加学生、再把课补排到前一天，详情页就成了「0 人」，
  老师根本点不了名。⚠️ 代价用户已知：真有后来才入班的学生也会出现在补排的旧课名单上，
  默认「出勤」会被扣课时，名字不对就手动标「请假」。⚠️ 详情页（`lesson_roster`）再多一支：
  这节课**已有点名记录**的人一律列上 —— 退班之后不能把当时的考勤和扣课时痕迹弄丢
- **排课按分钟填时长，课时保留两位小数**（用户 2026-11-25 定）：前端填「几小时 + 几分钟」，
  换算 `h + m/60` 后由 `services/lessons.normalize_hours()` **一个入口**舍到两位小数
  （1 小时 50 分 → **1.83 课时**）。扣课时、工资、余额全按这个数走。
  ⚠️ **别再给排课的课时加 0.05 粒度校验** —— 「0.05」只约束**充值 / 调整**这种手工数字，
  套到排课上会把 1.83 直接拦死。⚠️ 也别在库里另存「分钟数」第二套口径：`amount = -lesson.hours`
  和工资表 `hours × rate` 都以课时为准，两种口径迟早对不上
- **同一老师的课撞车只提醒、不强拦**（用户 2026-11-25 定）：`LessonTimeline.vue` 里按
  `teacher_id` 两两比区间，撞了描红边 + 轴上面列一句。**不同老师同时段是正常的**，别顺手拦掉；
  已取消的课不占时段，不参与比较。用户原话：「有重叠代表排课有问题」但要「先记下来回头再调」
- **时间轴配色只看角色，不看班级**（用户 2026-11-26 定）：`LessonTimeline` 的 `colored` prop ——
  老师自己看传 `false`，块**一律白底**（原话「老师自己看的时候五颜六色的看着难受」）；
  管理员看传 `true`，按 `teacher_id % 6` 取色，同一个老师永远同一色（管理员看的是「谁在上课」）。
  ⚠️ 别再按 `class_id` 上色
- **课时最小单位 0.05**（用户 2026-11-25 定）：**充值 / 调整**是这个粒度。⚠️ 余额要在**求和之后**
  舍到两位小数（`services/students.py` 的 `balance_subquery()` 和 `get_balance()` 两处都要，
  列表和详情不能各说各话）—— 0.05 在 SQLite REAL 上会飘出 `0.30000000000000004` 这种尾巴。
  **费率是钱、粒度不变**，别跟着改成 0.05
- **小班要满 3 人才能排课**（用户 2026-11-25 定）：1对3 / 1对4 / 1对5 在册人数 < `MIN_SMALL_CLASS_STUDENTS`（3）时 `create_lesson` 直接 400，提示里带上「只有 N 名学生」。⚠️ 门槛**只针对小班**（`is_small_class()`）——1对1 一个人、1对2 两个人本来就是这个数，套上 3 人门槛会让它们根本排不了课
- **连续排课**（用户 2026-11-27 定）：`POST /lessons/recurring`，从 `date` 起**每 7 天**一节，共 `weeks`（1~52）节；返回 `{created, skipped}`。
  ⚠️ 某一周已经有「同班 + 同老师 + 同一天 + 同一开始时间」的课（`status != cancelled`）就**跳过**并放进 `skipped` —— 不跳就是两节重复课、两份课时费。
  ⚠️ 校验只跑一次（同班同老师同时长），**全有或全无**；「跳过」不算失败。判定与 `create_lesson` 共用 `_prepare_scheduling()`
- **学生级别 N1~N5 只决定建档送的课时**（用户 2026-11-27 定，**数在 11-28 调过一次**）：
  `services/students.LEVEL_INITIAL_HOURS` = N1 60 / **N2 60** / N3 55 / N4 51 / N5 48，
  不填走 `config.default_student_hours`（48）。
  ⚠️ **只在建档那一刻生效**：`PATCH` 改级别只改标签，**不补也不扣课时** —— 否则「N5 改 N1」
  就是一个不发流水、偷发 12 课时的后门。流水备注里会写上「（N1）」，方便追溯
- **课时不够就整节课失败**（400，`detail` 里列出是谁、还剩多少、需要多少），**绝不扣成负数**。全有或全无，一个人都不写
- **上课内容 `lessons.content` 必填**：老师上完课要写「这节课上到哪了」。⚠️ 跟排课时的 `note` **是两列，不要合并**——合并了，完成上课时的写入会把排课备注吃掉
- **考勤一改，课时跟着重算**：`POST /lessons/{id}/attendance` 只动**差额**（该扣没扣的补上、不该扣的删掉），不是「全删重建」——重建会把原有流水的 `created_at` 抹掉，审计痕迹就没了
- **课时 = 小时数**：`amount = -lesson.hours`，不存在两套换算
- **老师在课程上只能操作自己的课**：`lesson.teacher_id == self` 才放行，否则 403。排课限管理员。⚠️ 老师调 `GET /lessons?teacher_id=` **传啥都没用**，服务端强制改回自己的 id
- **`PATCH` 只允许 `scheduled` 的课**（其余 409）：已完成的课改 `hours` 会让 `lessons.hours` 跟已写下的 `consume` 流水（-旧 hours）对不上。要改就取消重排
- **`DELETE` 允许 `scheduled` 和 `cancelled`，**只拦 `completed`（409）**（用户 2026-11-26 定）：
  已取消的课也允许真删 —— 取消时 `consume` 流水已经删干净了，剩下的只是考勤痕迹；
  不删的话这节课永远挂在班上，**有课记录的班级就永远删不掉**（生产冒烟 J4p 卡在这）。
  ⚠️ 已完成的课仍然不许删：那节课的课时费和扣课时都在流水上，删了工资表对不上账。
  要撤销请先「取消」（退课时）再删。判定在 `services/lessons.assert_deletable()`
- **课程生命周期冲突统一 409**（完成/取消/删除/改考勤的状态不对）。⚠️ 跟班级/学生用 400 表示「已经是停用状态」**不一样**，别照抄
- **取消课程要退回课时**：删掉该课的 `consume` 流水，学生余额自然回升；但 `attendance` 行**刻意保留**（「本来安排了后来取消」的痕迹）
- **三种「课时」不能混**：教师课时费 / 班级已上课时 / 学生独立余额
- **改期走审批**：老师 `POST /lessons/{id}/reschedule` 只往 `approvals` 写一条 pending，**课程时间当场不动**；管理员 `POST /approvals/{id}/approve` 才真的改 `lessons.lesson_date` / `start_time`。管理员自己改仍走 `PATCH /lessons/{id}`，**免审批、不产生待办**（审批人审批自己是走过场）。⚠️ 改期申请**只带日期和时间** —— 改 `hours` 动的是钱，换班换老师是取消重排，那些是管理员 `PATCH` 的范围
- **老师排课也走审批**（用户 2026-12-09 试运行反馈定）：`POST /lessons/request` 只写一条 `approvals.type='lesson_create'` 的 pending，**不建课**；管理员 `POST /approvals/{id}/approve` 按 `type` 分流，通过那一刻才建课。⚠️ `lesson_create.target_id = 0` 是**哨兵**（target_id NOT NULL、lesson rowid 从 1 起），**不是真的课**。⚠️ 老师只能给自己排：`LessonRequestCreate` 里**没有 `teacher_id`**，服务端强制 `actor.id`；要给别的老师排由管理员走 `POST /lessons`。⚠️ 提交时和通过时**各跑一次 `prepare_scheduling()`**（班级启用 / 小班满 3 人 / 时长 / 老师启用），期间情况变了通过会 400、申请仍 pending。⚠️ 同一老师 + 同班 + 同一天 + 同一开始时间已有 pending 时再提是 **400**，否则双击就是两节重复课
- **审批三种操作只允许 `pending`**（撤回 / 通过 / 驳回），其余 **409**「该申请已处理，请刷新后重试」（跟课程生命周期一路，**不是**班级/学生那种 400）。⚠️ 但「同一节课已有 pending 时再提申请」是 **400** —— 那是「你这次请求不合法」，不是状态冲突
- **`approve` 里要做第二次 `assert_scheduled`**：申请挂着的期间课可能已被完成或取消，那时再改它等于改一节已经扣过课时、工资表上已有记录的课 → 409。`tests/test_approvals.py::test_通过之前课程被完成会报409` 就是冲着这一行来的
- **申请理由必填、驳回理由选填**（用户 2026-10-10 定的）。理由空串一律存 `None`，库里只有「有理由 / 没理由」两种
- **`approvals.target_id` 不是声明外键**（裸 `int` 指向 `lessons.id`；`lesson_create` 用 **0** 当哨兵），而 SQLite 的 `INTEGER PRIMARY KEY` 会**复用**被删掉的 rowid → 悬空的审批会挂到一节毫不相干的新课上。所以 `services/lessons.delete_lesson()` 里**必须**跟着删审批行（它本来就在删 `attendance`，同一个修法）。⚠️ 但**完成 / 取消课程刻意不清** —— 那正是上面那条 409 守卫要拦的场景，管理员靠**驳回**清掉它
- **审批读模型（`services/approvals.py`）必须 `outerjoin`**，不是 `join`：课被删了那行也得能出得来（`ApprovalRead` 对缺失字段已兜底成 `None` / `""`）。⚠️ `lesson_create` 的课还不存在（`target_id=0`），`_to_read` 按 `type` 分支，班级名 / 老师名 / 课时从 payload 快照里出。`latest_for_lesson` 按 **`id desc`** 取最近一条（id 单调，同秒也定得出胜负），⚠️ 别「顺手修正」成 `requested_at`
- **审批列表按 `id` 升序**（先提的排前面）：那是份**待办**，老申请不该被新申请压到屏幕外面 —— 那正是最该先处理的那条
- **`/approvals/my` 只给老师看自己的**（2026-10-29 加回来）：课程详情页只带最近一条申请，提交过两次之后前一条（比如撤回的那条）就看不见了，所以「我的」页给一个入口列全部历史。它按 **`id desc`**（新的在上，跟 `latest_for_lesson` 同口径）。⚠️ 改期申请的撤回仍在课程详情页；**排课申请没有课程详情页**，所以 pending 时在「我的申请」页给一个撤回按钮。管理员调用拿到空列表，不额外 403
- **`payload` 只由 `services/approvals.py` 自己写、自己读**（`dump_reschedule` / `parse_reschedule`）。解析失败 → **500 不吞** —— 吞掉会让管理员对着一份「空的」申请点通过，课改了却看不出改了什么
- **计薪只算 `status='completed'` 的课**，课时费 = `hours × lessons.rate`（**快照**）。`GET /attendance/my`、`/summary`、`/export` 三处**共用 `services/payroll.month_rows()` 同一条查询**，汇总由明细行现加（不写 `GROUP BY`，免得引入第二种口径）——屏幕上看到多少，下载下来就是多少
- ★ **1对1 / 1对2 的课，考勤没人出勤（全请假 / 缺勤）不进工资表**（用户 2026-12-31 定）：这两档学生没来就不扣课时，老师也不能算这节课时费 → 学生账和工资表必须一致。⚠️ 判据是「`class_type` 属于 `PER_STUDENT_HOURS_TYPES` 且**有 attendance 行、但其中没有 `present`**」；小班 / 自定义班型请假也扣学生课时，照常算工资。⚠️ **没有任何 attendance 行的历史课**按旧口径保留（不误伤老数据 / 对拍测试）。只改 `services/payroll.month_rows()` 这一条查询，`/my`、`/summary`、`/export` 自动一起变
- **工资表必须与桌面版逐单元格一致**：那张表是交给领导的，格式一个字都不能改。⚠️ 是**单元格**一致不是**字节**一致（openpyxl 每次 `save()` 都往 `docProps/core.xml` 写时间戳）。`tests/test_export.py` 直接加载 `codes/desktop/excel_exporter.py` 对拍，`dist/records.json` 那份真实数据也再对一遍
- **工资表要用 `sum(hours × rate)` 先乘后加最后才舍入**：Excel 里合计那格是 `=SUM(F4:Fn)`，而 F 是未舍入的 `=D*E`。逐节舍入再相加会差一分钱
- **导出月份 `month` 必填，不做「省略 = 当月」**：服务器时区若是 UTC，月初 00:00~08:00 会把当月算成上个月。前端一律用 `monthOf(todayISO())` 按本地时间算好再传
- **已停用的老师照样能查、能导**：离职老师的历史工资是**欠着人家的**。⚠️ 查人时**不能**用 `get_active_teacher_or_400`（那个要求 `is_active`），按 id 查、查不到 404
- **Excel sheet 名必须清洗**：≤31 字符、不许含 `: \ / ? * [ ]`、重名加 `(2)`。⚠️ **重名只加后缀，绝不合并** —— 合并会把两个人的工资算进同一张表，那是少发一个人的钱
- **学生上课记录导出只认 `status='completed'` 的课**（用户 2026-12-09 试运行反馈）：`GET /students/{id}/lessons/export`，列日期 / 星期 / 开始时间 / 课时 / 班级 / 班型 / 任课老师 / 出勤 / 上课内容。⚠️ 请假、缺勤**照样列出来并标状态**（那也是真实考勤记录）；已取消、还没上的课不算。⚠️ 从 `attendance` 出发查，不从 `hour_transactions` —— consume 只能说「扣了课时」，小班请假的人也有 consume，证明不了人来没来。⚠️ 中文文件名走 `core/files.content_disposition`，跟工资表共用
- **班级上课记录导出**（用户 2026-12-23 定）：`GET /classes/{id}/lessons/export`，入口在**班级详情页**，**不按月**、全量导出这个班；只导 **`completed` + `cancelled`**（还没上的 `scheduled` 不导，用户原话「没上的导出来干啥」）。白底**不加底色**；顶部有班级名 + 任课老师（按课程出现顺序去重）；列：日期 / 时间段 / 课时 / 状态 / 备注（**备注 = `lessons.content` 上课内容**，不是 `note`）；时间段 = 开始 + `round(hours * 60)` 分钟（跟页面同一套）；最后一行「当前剩余课时」= 当前在册学生余额合计（不展开明细）。没有可导记录 → 400。⚠️ 实现在 `services/class_records.py` + `exporters/class_excel.py`
- **班级排课流水预览**（用户 2026-12-25 加）：`GET /classes/{id}/lessons` 返回该班**所有状态**（`scheduled` / `completed` / `cancelled`）的课，按日期、时间排序——**跟导出不同**（导出只导已完成 + 已取消）。登录即可看，**老师也能看到该班其他老师的课**（班级维度，跟班级详情 / 导出同权限）。前端页 `/classes/:id/lessons`（路由名 `class-lesson-list`，`class` 开头点亮底栏）
- **响应体不包一层**：成功直接返回数据，失败是 `{"detail": "..."}` + 状态码。前端判断成败看状态码，不看包装层
- **角色修改本期没做**：纯范围控制，不是因为有风险——改角色时 `user.id` 不变，历史不受影响。⚠️ **要加就直接加，绝不要用「新建号 + 改 `lessons.teacher_id`」来绕**，那才是真改写历史
- **账号只停用不删除**：`is_active=False`，记录留着。它挂在课程的 `teacher_id`、审批的 `created_by` 上
- **初始密码统一是 `00000000`**（`config.initial_password`，用户 2026-11-24 定）：建号、重置密码、重新启用都发这一个。⚠️ 别再改回 `generate_password()` 随机串 —— 反正首登强制改掉，随机会让管理员多一样要抄、要发、还容易抄错的东西（2026-11-24 用户就是照着旧文档抄错密码，卡了半小时）
- **登录连错 5 次锁 1 小时**（`users.failed_login_attempts` / `locked_until`，`config.login_max_attempts` / `login_lock_minutes`）：第 5 次就回 **423**「账号已锁定，请 N 分钟后再试」，**锁定期内不验密码**（否则等于告诉爆破的人密码对不对）；登录成功、管理员重置、重新启用三处都清零计数
- **停用 → 启用 = 重新发号**：密码打回初始值 + `must_change_password=True` + 解锁（`admin._reset_to_initial_password`）。⚠️ 判据必须带 `not target.is_active`，只在**真的从停用变启用**时重置；已启用的人再 PATCH（改名字时 body 顺手带 `is_active: true`）不能重置他在用的密码
- **忘记密码不做申请流**（用户 2026-11-24 定）：老师找管理员，管理员在后台调 `POST /admin/users/{id}/reset-password`，密码回到 `00000000`。**别去建队列表、别在登录页加死胡同入口**
- **班级和学生的 DELETE 语义不一样**：班级是**真删**（有课程记录时 400，停用走 `PATCH is_active=false`）；学生是**软删**。别看错
- **批量操作一律「全有或全无」**：入班、批量充值都是。有一个 id 无效就 400、**一行都不写**——部分成功会让用户不知道该不该重试，而重试会重复充值
- **手工流水只允许 `purchase` / `adjust`，`consume` 一律 400**。消耗只能由「完成上课」事务产生，否则 `uq_consume_once` 形同虚设（手工流水的 `lesson_id` 是 `None`，索引根本不拦）
- **课时余额允许为负 —— 但只对`adjust`**：手工纠错/退费不拦。「完成上课」**不在此列**（见上条，课时不够就整节课失败）
- **新生建档默认送 48 课时**：`config.default_student_hours`，**记一条真的 `purchase` 流水**（不是给字段塞个初值——余额是流水求和算的，塞初值会让流水列表不完整）。续费才需要手动充值。⚠️ **选了级别就按级别送**（见上面 N1~N5 那条），48 是「没填级别」的兜底
- **班级 `rate` 缺省按 `class_type` 查 `CLASS_RATES` 自动填**；类型不在表里又没给 rate 就 **400**，绝不静默落到 `DEFAULT_RATE`。PATCH 时**改类型不自动改价**
- **班级有在册人数上限**：`core/class_rules.py` 的 `CLASS_CAPACITY` 是唯一真相源，`/classes/rules` 把它带出去给前端做即时反馈。⚠️ **不是「1对N → N 人」的机械推导**——小班三档（1对3/1对4/1对5）**共用 5 人上限**，这是用户 2026-10-05 明确定的口径，别按 N 去推。认不出的类型**不限制**（历史自定义类型不该被拦死）
- **`GET /classes` 每行带 `student_names`**（2026-12-21 加）：当前在册学生的名字（按学生 id 排，与 `student_count` 同口径），供排课页按学生名 / 姓搜班级。`services/classes.active_student_names()` 一次查完，**没有 N+1**；只返回名字，不返回学生 id
- **入班时数「还要占几个名额」不能只数没有行的**：退过班又回来的人 `left_on` 会被清掉、照样回到在册名单，他**也要占名额**。判据是 `row is None or row.left_on is not None`；已经在册的重复入班是幂等跳过，不占新名额
- **改班级类型只在类型真的变了时查容量**：本来就超员的历史班如果连改个错别字都被拦，用户就没法自救了，只能去动数据库
- **超员的历史数据允许存在**：规则上线前建的班（dev 库里的 `YDY001N5` 是 1对1 装了 2 人）不会自动退还。做法是**拦住新增 + 界面上标「超员」**，让人工去移出，不写数据迁移脚本
- **枚举 CHECK 约束用 `enum_check()` 从 Python 枚举推导**（`models.py`），别手写 IN 列表——会漂移。⚠️ 往枚举里加成员后**生产库必须重建**，否则新值被 CHECK 挡在门外（测试库每次自动重建，所以测试会绿，别被骗）

### 本地开发

```bash
cd codes/server
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/init_db.py
python scripts/init_superadmin.py --phone 138xxxxxxxx --name 名字
uvicorn app.main:app --reload
```

浏览器打开 `/docs` 点着测。

---

## 前端规则（`codes/web/`）

**Vue 3 + Vite + Vue Router + Pinia**，手写 CSS（不引 UI 组件库），原生 `fetch`（不引 axios），JavaScript（不用 TS）。

```bash
cd codes/web
npm install
npm run dev      # http://localhost:5173，手机用 http://192.168.31.124:5173
npm run build
```

```
codes/web/src/
  main.js           # createApp + pinia + router + 给 client 接线
  router/index.js   # 路由表 + 全局守卫          ← web-only
  stores/auth.js    # 认证状态                   ← 可移植
  stores/meta.js    # 班级前缀规则 + 费率表 + 分类卡（启动取一次缓存住）
  api/client.js     # fetch 封装 + buildQuery    ← 架构可移植
  api/auth.js       # 认证接口                   ← 完全可移植
  api/classes.js    # 班级接口
  api/students.js   # 学生 + 课时流水接口
  api/lessons.js    # 课程 + 完成/取消/考勤接口
  api/payroll.js    # 计薪统计 + 工资表导出
  api/approvals.js  # 审批（管理员的待办 + 老师的「我的申请」）
  api/admin.js      # 用户列表（排课选老师用）
  utils/storage.js  # sessionStorage 适配器（关浏览器即登出）← 平台适配器 1
  utils/download.js # Blob 落盘（<a download>）  ← 平台适配器 2
  utils/date.js     # 日期工具（★ 见下面那条「别用 toISOString」）
  components/AppHeader.vue      # 顶栏（返回 + 标题 + 可选右侧按钮）
  components/TabBar.vue         # 底部导航栏（一级入口，按角色过滤「合同」）
  components/PasswordField.vue  # 带「显示 / 隐藏」眼睛的密码框（登录 + 改密都用）
  components/AppDialog.vue      # 应用内确认框（替代 window.confirm）
  components/LessonTimeline.vue # 课程日视图的「时间轴」那一档
  composables/confirm.js        # 确认框的全局状态 + confirmAction()
  composables/idleLogout.js     # 60 分钟无操作自动登出
  composables/pagination.js     # 列表分页（默认 5，可切 5/10/全部；页码、条数进 URL）
  styles/variables.css  # ★ 品牌变量，改配色只改这里
  styles/base.css       # reset + 通用类         ← web-only
  views/*.vue       # 页面（重写视图时才动）
```

### 必须遵守

- **主题色变量集中在 `src/styles/variables.css`**，主色 `#a9c5b3`。**不要引桌面版 Excel 那 12 个班级配色**——那套是「色差大、易区分」，和界面配色不是一个目的
- **所有请求走 `src/api/` 的封装**，不在页面里裸调
- **前端只写相对的 `/api`**：dev 靠 Vite 代理转发到本机 8000，生产靠 Nginx 反代。**不要写绝对地址**，否则手机访问时那个 `127.0.0.1` 会指向手机自己
- **`api/` 和 `stores/` 里不许出现 `document` / `window` / `localStorage` / `sessionStorage`**，**尤其不许 `import router`**——那会形成循环依赖，还会把 web 独有的路由拖进本该可移植的网络层。client 只认 `setTokenGetter` / `setUnauthorizedHandler` 两个回调，在 `main.js` 里接线。**平台差异只允许出现在 `utils/` 的适配器里，现在有两个**：`utils/storage.js`（存储，换 uniapp 改这一个）和 `utils/download.js`（下载 —— web 是 `<a download>`，uniapp 是 `uni.downloadFile` + `uni.saveFile`）。⚠️ 别把「不许出现 document」理解成「utils 也不行」，那会让下载无处可放；规矩的本意是**网络层和状态层必须可移植**
- **业务逻辑放 store 的 actions 或 `api/`**，view 只做「取值 → 渲染 → 调用」。**只有跨页面共享的状态才建 store**（现在只有 `auth` / `meta`）——班级、学生、课程这些页面各拉各的数据，store 反而是个多余的中转层，直接 `api/` + 局部 `ref` 就行
- **移动优先**：触控目标 ≥44px、不做「悬停才有」的交互、不用 `<table>`、宽度流式
- 权限按角色控制按钮显隐，**同一套页面**（老师看，管理员多几个按钮）。`auth.isAdmin` 已包含超管
- ⚠️ **账号管理不做页面**（用户 2026-11-12 定）：建号 / 停用 / 重置密码只有 `routers/admin.py` 那套接口，由管理员在后台（`/docs` 或脚本）操作。体量小，不值得做页；老师真正要的「改密码 / 看自己的课 / 下载本月课时记录」都在「我的」里。**别顺手去开一个账号管理 tab**
- **底部导航栏是全局的**：一级入口就是 `TabBar.vue` 那 5 个 tab（课程 / 班级 / 学生 / 合同 / 我的），`/` 直接落到「课程」。⚠️ **有 `<TabBar />` 的页面必须同时加 `page--tabbed` 类**，否则最后一行被压在底栏下面（`.page--tabbed` 只负责留白，底栏是 `fixed`、不占文档流）
- **一级页面（那 5 个 tab 的根页）`AppHeader` 必须传 `:back="false"`**：它们没有「上一页」，返回键要么把人送去莫名其妙的地方、要么原地不动，两种都像坏了。二级页（详情 / 表单）保持默认
- ⚠️ **表单页（新建 / 编辑）不放底栏**：填一半误触就全没了，那边用明确的「保存 / 取消」
- **「合同」tab 只给管理员看**：`TabBar` 按 `auth.isAdmin` 过滤，`router/index.js` 的守卫再兜一道（手输 URL / 旧书签也得挡），**不能只靠按钮隐藏**。⚠️ 守卫的判据是路由上的 **`meta.adminOnly`**，**不要**回去写 `to.name === 'contract-list'` 那种硬编码 —— 每加一个管理员页面就得回来改一次，漏了就是个静默的权限漏洞（审批待办 `/lessons/approvals` 也挂了同一个标记）
- ★ **审批待办页的名字故意叫 `lesson-approval-list`**（路径 `/lessons/approvals`，不是 `/approvals`）：`TabBar.isActive` 是剥掉 `-list` 后**按前缀**点亮 tab 的，名字以 `lesson` 开头才点亮「课程」tab。叫 `approval-list` 会**五个 tab 全灭**，用户看着就像页面坏了
- **「有 N 条申请待处理」横幅要日视图和月视图各放一条**（`LessonListView` + `LessonMonthView`）：它们是同一个「课程」页的两种视图，只放一边等于切过去就看不见待办了。样式是 `base.css` 里**共用**的 `.banner`（不放 scoped，同 `.lesson__content` 的先例）
- ⚠️ **横幅的角标放在 `onMounted`，不要进 `load()`**：`load()` 是 date / month 驱动的（翻一天跑一次），而审批数跟看哪天毫无关系，塞进去就变成翻一天拉一次审批。拉失败要**吞掉** —— 角标只是提醒，坏了不该把整个课程页拖下水
- **申请有两个去处，别混**：**当下那条**就地显示在课程详情页（`lesson.approval`，只带最近一条改期申请）；**全部历史**在「我的」页 →「我的申请」（`/me/approvals`，走 `GET /approvals/my`，排课 + 改期都列）。用户 2026-10-29 报的正是「提交两次后第一次看不见了」——那条撤回的记录一直在库里，只是详情页只取一条。⚠️ 改期申请的撤回仍在课程详情页；**排课申请没有课程详情页**，pending 时在「我的申请」页撤回
- ★ **「我的申请」页的名字仍是 `me-approval-list`**（路径 `/me/approvals`）：TabBar 前缀点亮要求以 **`me`** 开头（tab 名就是 `me`）。⚠️ 叫 `mine-approval-list` 会**五个 tab 全灭**——`mine` 和 `me` 不是前缀关系，这种错看着就像页面坏了
- **「我的申请」一页 10 条**（用户 2026-10-29 定的），页码在 **`route.query.page`**。分页是**前端切**的 —— 后端 `/approvals/my` 照样一次返回全部，一个老师一辈子的申请也就几十条，不值得为它加一套 `offset/limit/total` 契约。⚠️ 渲染前要**用总页数夹一次** `currentPage`（数据变少 / `?page=99` 手改会显示一张空白页，看着像没数据），并用 `watch([page, totalPages])` 把越界的 URL 修回来 —— **两个都要盯**，只盯 `totalPages` 会漏掉「数据压根没超过 10 条」那种（它没变化，`?page=5` 就一直挂在地址栏）
- **排课表单按角色切换「排课 / 申请排课」**（用户 2026-12-09 定）：老师那侧**不显示老师下拉**（后端强制就是自己）、必填申请理由、不显示连续排课；提交成功后停在本页说明「还没建课」，别跳去一个还不存在的课程详情页。管理员那侧跟以前一样直接排课
- ★ **页面垂直节奏统一在 `base.css` 的 `.page__inner > * + * { margin-top: 16px }`**：以前 `.card` / `.segmented` / `.list` / `.empty` 都没有下边距，靠三个视图各自的 scoped `.card { margin-top }` 打补丁，漏一个视图就贴死（用户 2026-10-29 报的「日期框和课程框严丝合缝」）。**新加块不要再单独补 margin-bottom**，相邻兄弟的外边距会合并，已有的 `.section`（20）/ `.toolbar`（16）/ `.hint`（16）不会被叠成两倍
- ⚠️ **`<input type="time">` 给的是 `HH:MM`，提交前要补 `:00`**（后端要 `HH:MM:SS`）；反过来显示时用 `formatTime()` 截回 `HH:MM`。改期表单和排课表单都踩这个
- **组件只抽真正重复的东西**：现在只有 `AppHeader.vue` / `TabBar.vue` / `PasswordField.vue` / `AppDialog.vue` / `LessonTimeline.vue` 五个，理由都一样——**重复次数够多，且内部有点真逻辑**（返回/标题的组合、tab 高亮与角色过滤、密码显隐、对话框的 Promise 与遮罩、时间轴的叠簇分栏）。**列表行、表单字段、三态分段控件、分类卡都用 CSS 类不抽组件**——组件越抽象，移植 uniapp 时越要整个重写（`div`→`view` 的映射藏在组件里），CSS 抄过去便宜得多
- ★ **确认框一律 `await confirmAction({...})`，不要 `window.confirm()`**（用户 2026-11-25 定，全部 8 处已换完）：小程序里**根本没有** `window.confirm`，uniapp 下得换 `uni.showModal`。包在 `composables/confirm.js` 里之后，**移植时只改那一个文件**，8 个调用点一行不动——直接写 `window.confirm` 就变成移植时逐处重写。`<AppDialog>` 在 `App.vue` 里**只挂一次**（全局单例），别在每个页面各放一个。⚠️ 遮罩 `z-index: 100` 是为了压过 `TabBar` 的 10
- ★ **60 分钟无操作自动登出**（用户 2026-11-26 定）：`composables/idleLogout.js` 在 `App.vue` 里
  **只挂一次**。点 / 键盘 / 滚动 / 触摸都算「有操作」，30 秒对一次表；⚠️ `visibilitychange`
  切回前台时**必须立刻对一次表** —— 手机后台会限制定时器，只靠 `setInterval` 的话
  锁屏两小时回来还能接着用。登出后 `replace` 到 `/login?idle=1`，登录页据此显示一句
  「超过 60 分钟没有操作，已自动退出登录」，别让人以为是被踢了。⚠️ 这是**前端**措施，
  token 本身的有效期没动
- ★ **关闭网页 / 浏览器就要重新登录**（用户 2026-12-21 定）：token 放 **`sessionStorage`**
  （`utils/storage.js`），不是 localStorage —— 同一个标签页刷新 / 站内跳转还在，
  关标签页 / 浏览器就清空。⚠️ 最后操作时间也存 sessionStorage，`idleLogout` 在 `onMounted`
  时立刻 `check()` 一次 —— 浏览器会话恢复会把 sessionStorage 一起恢复，不先对表就会
  从「现在」重新开始计时。⚠️ `api/` 和 `stores/` 仍然不许直接碰 storage，只走 `utils/storage.js`
- ★ **逐节明细是独立页**（用户 2026-12-21 定）：`/me/payroll`（路由名 `me-payroll`，`me` 前缀点亮
  「我的」）；「我的」页只留「查看逐节明细（N 节）」按钮。新页面复用 `usePagination`，
  默认 5 条、可切 5 / 10 / 全部；`month` / `page` / `size` 都进 URL
- ★ **排课选班级是搜索框 + 列表，不是原生下拉**（用户 2026-12-21 定）：按班级名或**在册学生名**
  （只输一个姓也行）子串匹配，同姓在不同班都列出来。数据来自 `GET /classes` 每行的
  `student_names`（`services/classes.active_student_names()` 一次查完，别在页面里 N+1）
- ★ **班级排课流水 / 学生课时流水都是独立页**（用户 2026-12-25 定）：
  `/classes/:id/lessons`（路由名 `class-lesson-list`，`class` 前缀点亮「班级」）和
  `/students/:id/hours`（路由名 `student-hours`，`student` 前缀点亮「学生」）；
  两者都复用 `usePagination`（默认 5、可切 5 / 10 / 全部，`?page=` / `?size=` 进 URL）。
  ⚠️ 班级详情在册学生卡片**不显示入班日期**（`joined_on` 是「点加入那天」，其他人会误解）
  — 用户 2026-12-25 定（bug_015）
- ★ **完成上课后「顺排下一节」**（用户 2026-12-25 定，方案 B）：只在 `LessonDetailView` 刚点完
  「完成上课」成功之后出现一次性卡片（`nextPrompt`，刷新 / 离开就没了，回头再排走正规流程）。
  只选日期（默认原课日期 + 1 天）；复制班级 / 老师 / 开始时间 / 课时 / 排课备注 `note`；
  **不复制上课内容 `content`**、费率按班级当前重新快照。管理员直接 `createLesson` 并跳新课详情；
  老师走 `requestLesson`（理由自动「续排（原课 YYYY-MM-DD）」）。⚠️ 同班 + 同老师 + 同一天 +
  同一开始时间已有没取消的课要拦（管理员前端查当天该班课，老师后端 `lesson_create` 也会拦）
- ★ **班级 / 学生列表默认一页 5 个，可切 5 / 10 / 全部**（用户 2026-11-27 定「不然看着太多了」，2026-12-09 加切条数）：
  用 `composables/pagination.js` 的 `usePagination(items)`，页码进 `?page=`、每页条数进 `?size=`（`all` = 全部）。
  ⚠️ 换搜索条件 / 切分类卡要 `resetPage()`（只回第 1 页、**保留条数**），否则搜完停在第 3 页、结果只有两条就是空白页。
  ⚠️ 分页是**前端切**，后端列表接口没有 offset/limit（几十条数据，不值得加）。
  ⚠️ **班级详情「加学生」的候选名单也要分页**：用 `usePagination(candidates, { syncUrl: false })`，
  它是同一页面临时打开的面板，页码 / 条数走组件内状态，**不要占 URL**，别和班级列表的 `?page=` / `?size=` 打架
- **分页条只在「超过 5 条」或「用户主动选了非默认条数」时出现**：列表只有 3 条时不显示；
  但选了 10 / 全部后要留着，否则没法切回 5 条。`base.css` 的 `.pager--stack`（竖排）+
  `.pager__sizes`（条数选项在上）/ `.pager__nav`（上一页左、页码居中、下一页右）是给
  「每页条数」那套用的；`.pager` 原样保留给 `MyApprovalListView` 的单行分页。
  ⚠️ 条数按钮用 `.pager__size`（32px 扁按钮），**不要再套 `.segmented`** —— 那套是
  44px 的大分段控件，塞进来又高又会把「10 条」挤成两行（bug_013）
- **对话框和页面提示是两个东西**：「要不要做」用 `confirmAction`（有取消）；「做完了 / 出错了」用页面里的 `.notice` / `.alert`。⚠️ 两者**互斥**：动手前先把两条都清空（`error.value = ''; notice.value = ''`），**且必须在校验之前**——写在 `busy.value = true` 后面，校验失败 `return` 时根本走不到，上一次的成功提示就留在屏幕上（用户 2026-11-25 报的 C11 就是这个）
- **密码框一律用 `components/PasswordField.vue`**，不要手写 `<input type="password">`。眼睛图标是**标配**（用户 2026-10-05 定的），默认闭眼。里面的 toggle 按钮**必须写 `type="button"`**——漏了它就会触发表单提交
- **班级规则、容量、分类卡都不要在页面里硬编码**，走 `stores/meta.js` 取 `GET /classes/rules`（`classTypeRule()` 判前缀、`capacityFor()` 查上限、`classTabs` 出列表顶部的卡）。那份只做**即时反馈**（输入 YDY001 自动锁 1对1、班级满了就把「加学生」置灰），**真相源在后端** `core/class_rules.py`，两边不一致也写不进脏数据
- **班级列表的分类卡上必须是「人话」**（`总览 / 1对1 / 1对2 / 小班`），**不是 `YDY / YDE / XB` 这种内部编码**——老师看不懂编码（用户 2026-10-07 报的 bug 004）。卡由后端 `CLASS_TABS` 出，`key`（ASCII，只进 URL query）和 `label`（中文，给人看）**故意分开**，别为了省事把 `label` 改成 `key`
- **分类卡筛的是 `class_type`，不是班级名前缀**：历史遗留的自定义班名（「沐晨提高班」这种）没有 `YDY/XB` 前缀，按前缀筛会让它们只在「总览」里出得来、切到「1对1」就凭空消失。「总览」那张卡是前端自己加的第一张（`types: null` = 不筛）
- **扣课时的口径前端也不写死**：`LessonRead` 把 `class_type` 透出来，详情页据此标「按当前勾选：不扣课时」、拼确认框话术。**真相源同样在后端**，前端只负责让老师点之前就看见
- **图标资源在 `assets/design/icon570/`**（`1.用户界面/` 下的 svg）。许可证见 `许可证.txt`：**允许商用、无需署名**，禁止的是转售图标包本身。用法是**把 path 的 `d` 内联进组件**（不引图标库、不加构建依赖），并把 `fill` 改成 `currentColor` 好跟着文字色走

### 容易写错的地方

- **登录失败的 401 和 token 过期的 401 是同一个状态码**。client 里判定「会话失效」必须是 **`status === 401 && 本次请求带了 token`**，否则用户输错一次密码就会被踢出登录态
- **改密接口只回 `{message}`，不回 user**。前端得自己把本地的 `must_change_password` 置回 false
- **取「今天」不能写 `new Date().toISOString().slice(0, 10)`**——那是 **UTC** 日期，中国 UTC+8 在本地 00:00~08:00 会取出**昨天**，入班/移出日期整整差一天。用 `utils/date.js` 的 `todayISO()`。**加减天数同理**，用 `shiftDays(iso, n)`（本地构造 + `setDate`），别对 `Date` 对象做 `toISOString()`。⚠️ **月份是同一个坑的月份版**：取当月用 `monthOf(todayISO())`、翻月用 `shiftMonths(month, ±1)`，写成 `toISOString().slice(0, 7)` 就会在每月头几个小时查到上个月。**月历网格**同理，用 `monthDays(month)` / `monthGrid(month)` / `moveDayToMonth(iso, month)`（`utils/date.js`）。⚠️ 里面 `monthDays` 的 `new Date(y, m, 0)` **三处看着都像 off-by-one，合起来才是「第 m 月的最后一天」**——别「顺手修正」成 `new Date(y, m - 1, 0)`，那会变成上个月末
- **两种时间字段别混着处理**：`created_at` 是带 `Z` 的 UTC 串，`new Date()` 能正确转到本地时区（用 `formatDateTime()`）；`joined_on` 这类**业务日期**是裸 `YYYY-MM-DD`，**原样显示就好**（用 `formatDate()`）——拿去 `new Date()` 会被当成 UTC 午夜，在本项目用的 UTC+8 是碰巧没事，换个时区就是前一天
- **`start_time` 是第三个时间种类**：`HH:MM:SS` 的**纯时间**，没有日期也没有时区，**永远别 `new Date()`**，用 `formatTime()` 截成 `HH:MM` 显示。反过来，`<input type="time">` 给的是 `HH:MM`，**提交前要补 `:00`**
- **视图的状态放 URL 不放组件**：课程日视图选中的日期是 `route.query.date`（`/lessons?date=2026-10-05`），不是 `ref`。这样「进详情→返回」不丢日期、刷新还在当天、链接能直接发人。**用 `watch(date, load)` 而不是在每个入口手动调** —— 浏览器前进/后退也会改 query。班级列表选的分类卡同理（`/classes?prefix=YDY`）。⚠️ **日视图内部的「列表 / 时间轴」也进 query**（`?view=timeline`）：进详情再返回、刷新都要还在时间轴上，所以 `openLesson()` 和详情页的 `goBackList()` 都得把它带上。⚠️ **翻日期（前一天 / 后一天 / 选某天 / 今天）的 `goTo()` 也必须保留 `view=timeline`** —— 掉过（2026-12-23 修），切哪一档只能用户手动点
- ⚠️ **时间轴的块尾 = `start_time + hours`**（后端不存 `end_time`）：2026-11-25 起排课按
  **分钟**填时长、课时保留两位小数，所以算出来的结束时间是准的（课程详情页的「09:00 – 10:45」
  和时间轴共用同一套算法）。**别在别处再写一遍这个换算**
- **月视图的「哪个月」由 `date` 派生，不要再开一个 `month` query 参数**：`month = computed(() => monthOf(date))`，翻月就是 `replace({ query: { date: moveDayToMonth(date, 新月) } })`（**把「几号」带过去**，10-31 翻到 11 月要落在 11-30）。两个参数就是两个真相源，必然出现「网格画 10 月、下面列表列 3 月」这种自相矛盾的屏。⚠️ 同一个道理，`load()` **只依赖 `month`**（点某一天不该重拉整月），当天的列表在本地筛；而且**格子徽标和当天列表是两个口径** —— 徽标不数已取消的课，列表照样列出来（跟日视图 `listLessons({date})` 一致）
- ★ **月视图内部还有「月历 / 详情」两档**（2026-12-23 用户定）：`?view=detail` 进 query；详情档把月历格子换成按周折叠列表，展开的周用 `?weeks=YYYY-MM-DD,…`（可同时多周），翻月 / 点今天要保留 `view=detail` 但清掉 `weeks`。详情档**不显示已取消的课**、没课的那天只留日期空白、每条课只显示 `开始时间 + 班级名（省略号）+ 任课老师`，点行进详情
- ★ **渲染函数里抛异常，Vue 会丢掉整次更新、DOM 冻在上一帧 —— 页面上什么都不显示，接口却是 200**
  用户 2026-10-05 报的「新建学生保存后一直显示加载中」就是它：详情页读 `detail.transactions`，而那个字段当时只挂在 `/students/{id}/hours` 上、没进详情。`undefined.length` 抛 TypeError → 页面冻在「加载中…」→ **后端日志干干净净**（接口确实返回了 200），只有浏览器控制台看得见。
  **两个后果**：① 页面里读的每个字段，都要对得上后端 schema（`response_model` 定了什么就有什么，改后端时先看谁在消费）；② **「一直加载中」不等于网络慢/卡住**，先看控制台，别急着查网络。可选加一个全局 `app.config.errorHandler` 把这类错误亮出来（尚未加，见开发日志）
- ★ **`router.push/replace({ name: 'xxx' })` 里的名字不存在时，vue-router 5 是「抛异常」不是「静默跳过」** —— 而那个 throw 会落进调用方最近的 `catch` 里，变成一个**完全不相干的报错**。
  2026-10-10 修掉的 `ChangePasswordView.vue` 就是：`router.replace({ name: 'home' })`，而 `home` 随「我的」页上线被删掉了、这行没跟着改。**后果**：密码明明改成功了，用户却看到一屏红字、人卡在改密页上（刷新一下就好，所以特别难复现）—— 每个首次登录被强制改密的新老师都会撞上。
  **教训**：删路由时**全局搜一遍那个名字**；`catch` 里包的代码越「不可能出错」，越容易把这种错误伪装成别的东西

---

## 当前状态

### 桌面版
- [x] v0.1 核心 MVP
- [x] v0.1.1 体验改进
- [x] v0.2 费率管理 + 历史加载
- [x] v0.3 班级名 + 高对比配色 + 日期筛选
- [x] 迁移至 `codes/desktop/`（2026-09-26，打包链路已验证）
- [x] v0.4 班级名 → 班级类型 联动（2026-10-04，**该前缀规则后端 Phase 3 需复用**）

### 课程管理系统（v1.0）
- [x] 方案设计 v3（`docs/后端方案设计.md`）
- [x] 实施计划（`docs/实施计划.md`）
- [x] **Phase 0** 环境搭建（2026-10-04 上线，`https://jiaowu.palmsugar.cn`，重启自愈 + 备份恢复已实测）
- [x] **Phase 1** 后端：登录 + 角色 + 账号管理（2026-10-04，64 个测试全绿）
- [x] **Phase 2W** Web 版起步：脚手架 + 登录闭环（2026-10-05）
- [x] **Phase 2+3 后端 + Web 页面**：班级 / 学生 / 课时余额（2026-10-05，168 个测试全绿）
  > 顺手修了枚举 CHECK 约束一条都没落库的缺陷，**删库重建**才生效（见 `docs/实施计划.md` 第三节）。
- [x] **Phase 2 验收完成**：lessons + attendance（2026-10-05，224 个测试全绿）
  > 排课 / 完成上课（= 提交考勤 + 扣课时）/ 取消退课时 / 事后改考勤，
  > 配套 Web 课程日视图 + 详情考勤页 + 排课表单。**月视图日历当时未做**（2026-10-09 已补上）。
- [x] **一轮体验修正**（2026-10-05，254 个测试全绿）
  > 底部导航栏（`TabBar`）+ 5 个一级入口；密码框眼睛图标；修学生详情页卡「加载中」；
  > 班级分类卡与人数上限；
  > **扣课时口径改成按班型**（1对1 只扣出勤，其他班型扣全员）、课时不足整节课失败、
  > 新生默认送 48 课时、上课内容必填、合同管理占位入口。**生产库要跑一次
  > `scripts/migrate_add_lesson_content.py`**（`lessons` 表加了 `content` 列）。
- [x] **二轮体验修正**（2026-10-07，260 个测试全绿）
  > **扣课时口径再改一版**：1对2 也归进「只有出勤才扣」（原本只有 1对1），
  > 规则本体是 `core/class_rules.PER_STUDENT_HOURS_TYPES`；
  > **班级分类卡改成人话**（`总览 / 1对1 / 1对2 / 小班`，不再是 YDY / YDE / XB），
  > 且改成按 `class_type` 筛而不是按班级名前缀（修 bug 004）。
  > **无表结构变更，生产库不用跑脚本**。
- [x] **Phase 4：计薪统计 + 导出 Excel**（2026-10-08，296 个测试全绿）← **里程碑「能替代桌面版」达成**
  > `GET /attendance/my`（我的课时数 + 逐节明细）/ `/summary`（管理员）/ `/export`（.xlsx），
  > 三者共用 `services/payroll.month_rows()` 同一条查询。导出**逐单元格与桌面版一致**，
  > `tests/test_export.py` 直接加载桌面版导出器对拍。入口挂在「我的」页（不新增 tab）：
  > 月份选择 + 本月计薪 + 逐节明细 + 下载工资表，管理员多一张「全部老师」卡。
  > **无表结构变更，生产库不用跑脚本。**
- [x] **月视图日历课表**（2026-10-09，296 个测试全绿 —— 后端零改动）
  > 课程页顶部「日 / 月」分段控件；月历格子有课的天标浅绿底 + 右下角节数徽标
  > （已取消的不计入），点某天就地展开那天的课程列表。**`date` 单一真相源**：
  > 「哪个月」由 `monthOf(date)` 派生，没开第二个 query 参数。
  > **后端一行没改** —— `GET /lessons?month=YYYY-MM` 从 Phase 2 就是给月视图预留的。
- [x] **Phase 5：审批流**（2026-10-10，339 个测试全绿）
  > 老师 `POST /lessons/{id}/reschedule` 提改期申请 → 管理员在**课程页顶部横幅**上看到待办
  > → `GET /approvals?status=pending` 列表 → 通过（真的改课）/ 驳回（留原因，选填）。
  > 全程留痕，`LessonDetailRead.approval` 把**最近一条**（任何状态）带到课程详情页，
  > 老师那侧就地显示状态 + 撤回。
  > **`approvals` 表和 `ApprovalStatus` 枚举从后端第一版骨架就在**（生产库 2026-10-05
  > 重建时已建）—— **无表结构变更，生产库不用跑脚本，部署只是 `git pull` + 重启**。
  > 顺手修了三个小 bug：`ChangePasswordView` 的 `{ name: 'home' }`（改完密码弹红字，
  > 见上面「容易写错的地方」）、`MineView` / `HomeView` 里两句过时提示。
- [x] **手测反馈修正**（2026-10-29，345 个测试全绿）
  > ① **我的改期申请**：「我的」页 + `/me/approvals`（`GET /approvals/my`）列全部历史，一页 10 条——
  > 课程详情页只带最近一条，提交两次后前面那条就看不见了（用户报的）；
  > ② **还没到的课不能做考勤**：`complete` 对 `lesson_date > today_cn()` 一律 400，
  > 当天和以前照常，**所有人**（含管理员）都拦，改期走审批不受影响；
  > ③ **页面垂直节奏**：`base.css` 的 `.page__inner > * + *` 统一 16px，
  > 修掉「日期框和课程框贴死」，删了三处视图里的 scoped 补丁；
  > ④ `core/time_rules.today_cn()`：业务日期按固定 UTC+8 算，别让 UTC 服务器在早上判错。
  > **无表结构变更。**
- [x] **登录安全三件套 + 首次 Web 前端部署**（2026-11-24，352 个测试全绿）
  > 连错 5 次锁 1 小时（423，锁定期内不验密码）、初始密码统一 `00000000`、
  > 停用 → 启用 = 重新发号、忘记密码走管理员重置（不做申请流）。
  > ⚠️ `users` 加了 `failed_login_attempts` / `locked_until` 两列，
  > **生产库要跑 `scripts/migrate_add_login_lockout.py`，先迁移再重启**（见 `docs/部署清单.md`）。
  > 同一天把 Web 前端的 `dist/` 首次发上生产（`/srv/muchen/web`，服务器没装 Node，靠本地 build + 传包）。
- [x] **手测反馈第二批 + 日视图时间轴**（2026-11-25，359 个测试全绿）
  > ① 密码错时告知还剩几次；② 课时最小单位 0.5 → **0.05**（余额求和后舍两位）；
  > ③ **1对2 考勤必须整班一致**（后端拦 400，覆盖 10-07 的按人计）；
  > ④ **小班满 3 人才能排课**；⑤ `window.confirm` / `alert` 全换成应用内 `AppDialog`（为 uniapp 铺路）；
  > ⑥ 学生 / 班级列表补 `page--tabbed`（底部菜单遮内容）；⑦ 日视图加「列表 / 时间轴」开关；
  > ⑧ C11：提交前先清旧的成功提示。**无表结构变更。**
- [x] **排课按时长填 + 时间轴撞车提醒**（2026-11-25，362 个测试全绿）
  > 表单改成「几小时 + 几分钟」，课时 `h + m/60` **保留两位小数**（`normalize_hours()` 一个入口）；
  > 详情页时间显示 `09:00 – 10:45`；时间轴同一老师撞车描红 + 顶部一句提示，**只提醒不强拦**。
  > 顺手清了本地开发库的 8 节测试课（生产库本来就是空的）。**无表结构变更。**
- [x] **`bug_012` 考勤名单新口径 + 时间轴配色**（2026-11-26，363 个测试全绿）
  > ① 考勤名单改按 **现在在册 ∪ 上课当天在册 ∪ 已点名**（`_roster_filter()`），
  > 补排旧课不再变成「0 人」—— 起因是入班日期记的是「点加入那天」，不是真实入班日；
  > ② 时间轴：老师自己看**白底**，管理员看**按老师分色**（不再按班级）；③ 用户手改的
  > 详情页文案（课时费 / 改到几点开始）保留。**无表结构变更。**
- [x] **60 分钟无操作自动登出 + 已取消的课可以删**（2026-11-26 当天晚些，364 个测试全绿）
  > ① `composables/idleLogout.js`（`App.vue` 挂一次）：60 分钟没点没滑就踢回登录页，
  > 带一句说明；切回前台立刻对表。② `DELETE /lessons/{id}` 从「只许已排课」
  > 放宽到「已排课 + 已取消」，**已完成的仍然 409**（`assert_deletable()`）——
  > 起因是生产冒烟 J4p：课上完 → 取消 → 课还挂在班上，班级就永远删不掉。
  > **无表结构变更。**
- [x] **连排 / 学生级别 / 列表分页**（2026-11-27，376 个测试全绿）
  > ① **连续排课**：排课页勾「连续排几周」→ `POST /lessons/recurring` 每 7 天一节，
  > 那一周已有同样的课就跳过并告诉你跳了哪几周；② **学生级别 N1~N5** 决定建档送的课时
  > （60/55/51/51/48，改级别不补课时）；③ 班级 / 学生列表**一页 5 个**，页码进 URL。
  > ⚠️ `students` 加了 `level` 列，**生产要先跑 `migrate_add_student_level.py` 再重启**。
- [x] **试运行反馈第一批**（2026-12-09，405 个测试全绿）
  > ① **老师也能排课，但要管理员批准**：`POST /lessons/request` 只写一条
  > `type='lesson_create'` 的待审批申请（`target_id=0` 哨兵），管理员通过才建课；
  > 老师只能给自己排、理由必填、同一时段不能有两条 pending。管理员排课仍免审批。
  > ② **学生上课记录导出**：`GET /students/{id}/lessons/export`，xlsx 含日期 / 星期 /
  > 时间 / 课时 / 班级 / 班型 / 老师 / 出勤 / 上课内容；只含已完成课程，请假缺勤也列。
  > ③ 学生到课证明（签名等）只写方案，见 `docs/试运行反馈.md` F3。
  > ④ **列表每页条数可切 5 / 10 / 全部**，班级加学生的候选名单也分页（见 F4）。
  > **无表结构变更。**
- [x] **试运行反馈第二批**（2026-12-21，406 个测试全绿）
  > ① **关闭网页即登出**：token 改放 sessionStorage，最后操作时间也持久化（F5）。
  > ② **逐节明细独立页**：`/me/payroll`（`me-payroll`），「我的」页只留按钮；默认 5 条、
  > 可切 5 / 10 / 全部（F6）。
  > ③ **排课选班级改成搜索框 + 列表**：按班级名 / 学生名（姓也行）搜，
  > `GET /classes` 每行带 `student_names`（F7）。**无表结构变更。**
- [x] **试运行反馈第三批**（2026-12-23，415 个测试全绿）
  > **班级详情页导出上课记录**：`GET /classes/{id}/lessons/export`；已完成 + 已取消
  > 全量导出（已排课不导），白底不配色，顶部班级名 / 任课老师，列日期 / 时间段 / 课时 /
  > 状态 / 备注（上课内容），最后一行当前剩余课时（在册学生余额合计）。
  > 另：月视图加「月历 / 详情」两档（详情按周折叠，可多周展开，不显示已取消，没课留空）；
  > 修日视图时间轴翻日期掉回列表（`goTo` 保留 `view=timeline`）。
  > 学生到课签名（F3）仍暂缓。**无表结构变更。**
- [x] **试运行反馈第四批**（2026-12-25，419 个测试全绿）
  > ① 班级详情隐藏入班日期（bug_015）；② 班级详情「详情预览」→ `/classes/:id/lessons`
  > 排课流水（所有状态、可分页）；③ 学生详情「查看课时流水」→ `/students/:id/hours`
  > （独立页、可分页）；④ 完成上课后「顺排下一节」（方案 B，仅当次出现，管理员直接建 /
  > 老师走审批，复制备注、不复制内容、费率重新快照）。**无表结构变更。**
- [x] **试运行反馈第五批**（2026-12-31，423 个测试全绿）
  > **请假 / 缺勤（没扣学生课时）的 1对1 / 1对2 课不再进工资表**；
  > 小班 / 自定义班型照常算；无 attendance 行的历史课按旧口径保留。
  > 只改 `services/payroll.month_rows()`，`/attendance/my`、`/summary`、`/export` 一起生效。
  > **无表结构变更。**
- [ ] **下一步**：Phase 6 微信小程序

---

## 参考资源

| 文档 | 内容 |
|---|---|
| `docs/实施计划.md` | **★ 实施计划**：目录结构、DDL、接口、Phase 0 清单 |
| `docs/手测流程.md` | **全系统手测脚本**（A~J 分组编号用例），交付给用户照着点 |
| `docs/发版操作手册.md` | **★ 日常发版复制粘贴清单**：确认推送 → 后端 pull/重启 → 前端 build/上传 → 验证；含迁移和 git 包备用 |
| `docs/部署清单.md` | 首次部署、Nginx 配置、历次迁移记录（日常发版不用整篇看） |
| `docs/后端方案设计.md` | 技术方案 v3（决策依据、三种课时、部署方案） |
| `docs/2026-09-17-需求讨论记录-课程管理系统.md` | 本轮讨论全过程与 16 条决策 |
| `docs/PRD.md` | 产品需求文档 |
| `docs/开发日志.md` | 各版本开发记录 |
| `docs/2026-05-31-需求讨论记录.md` | 项目最初需求讨论，含 Excel 格式解析 |
| `docs/2026-09-13-需求讨论记录-v0.3.md` | v0.3 需求讨论 |
| `notes/pyinstaller-packaging.md` | PyInstaller 打包学习笔记 |
| `assets/design/screenshot_original-effect.png` | 目标效果图 |
| `assets/reference/2026沐晨_4月工资结算表-梁筱.xlsx` | 参考 Excel 文件 |
