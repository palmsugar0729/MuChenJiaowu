"""课程与考勤 —— ★ 完成课程事务，**全系统唯一扣课时的入口**。

⚠️ 与 services/classes.py 相同的约定：**这里不 commit**，落库由 router 统一做。
   所以「完成课程」那六步天然在同一个事务里 —— 中途任何一步抛错都整体回滚，
   不会出现「考勤写了、课时没扣」这种半截状态。

⚠️ 关于 docs/实施计划.md §4.1 写的 `BEGIN IMMEDIATE`：**刻意没有实现**。
   `session.get()` 一执行，SQLAlchemy 2.0 的 autobegin 就已经开了事务，
   此时再手动 BEGIN 会直接报「cannot start a transaction within a transaction」。
   而它想防的那件事（两个管理员同时点完成 → 扣两次）已经由 `uq_consume_once`
   从数据库层兜住了：第二个事务写 consume 时撞唯一索引 → IntegrityError →
   router 回滚并回 409。真正要写的代码是**在 router 里 catch IntegrityError**。
"""

from calendar import monthrange
from datetime import date as Date
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import and_, delete as sa_delete
from sqlmodel import Session, func, or_, select

from app.models import (
    Approval,
    Attendance,
    AttendanceStatus,
    Class,
    ClassStudent,
    HourTransaction,
    Lesson,
    LessonStatus,
    Role,
    Student,
    TxnType,
    User,
    utcnow,
)
from app.core.class_rules import (
    MIN_SMALL_CLASS_STUDENTS,
    charges_only_present,
    is_small_class,
    requires_uniform_attendance,
)
from app.core.time_rules import today_cn
from app.services.classes import active_member_count, get_class_or_404
from app.services.students import balance_subquery, get_balance

_BAD_REQUEST = status.HTTP_400_BAD_REQUEST
_FORBIDDEN = status.HTTP_403_FORBIDDEN
_NOT_FOUND = status.HTTP_404_NOT_FOUND
# 课程生命周期冲突统一 409。注意这与班级 / 学生模块用 400 表示「已经是停用状态」
# 不同 —— 那些是「状态不对」，课程这边是「资源当前状态不允许这个操作」，语义上更贴 Conflict。
_CONFLICT = status.HTTP_409_CONFLICT


# ── 查询 ──────────────────────────────────────────


def get_lesson_or_404(session: Session, lesson_id: int) -> Lesson:
    lesson = session.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(status_code=_NOT_FOUND, detail="课程不存在")
    return lesson


def assert_can_access(actor: User, lesson: Lesson) -> None:
    """老师只能看 / 操作**自己的**课；管理员不受限。

    读和写用的是同一条规则，所以只有一个函数：老师翻不到别的老师的课，
    自然也改不了。管理员能排课、能取消，也就能看全部。
    """
    if actor.role == Role.teacher and lesson.teacher_id != actor.id:
        raise HTTPException(status_code=_FORBIDDEN, detail="只能查看和操作自己的课程")


def lesson_names(session: Session, lesson: Lesson) -> tuple[str, str, str]:
    """(班级名, 老师名, 班型)。列表走 JOIN，详情走这个 —— 两次主键查询，够用。

    `class_type` 是给前端用的：老师点「完成上课」之前得知道这节课**谁会被扣**，
    而那是按班型分的（1对1 只有出勤的扣，其他全员扣）。让界面自己写死一句
    两种口径都涵盖的废话，不如把班型给过去，由 `class_rules` 的口径决定显示什么。
    """
    klass = session.get(Class, lesson.class_id)
    teacher = session.get(User, lesson.teacher_id)
    return (
        klass.name if klass else "",
        teacher.display_name if teacher else "",
        klass.class_type if klass else "",
    )


def month_bounds(month: str) -> tuple[Date, Date]:
    """`YYYY-MM` → (月初, 月末)。格式不对就 400，别让它悄悄变成空结果。"""
    try:
        year_text, month_text = month.split("-")
        year, mon = int(year_text), int(month_text)
        first = Date(year, mon, 1)
    except (AttributeError, ValueError):
        raise HTTPException(
            status_code=_BAD_REQUEST, detail="month 参数格式应为 YYYY-MM"
        ) from None

    return first, Date(year, mon, monthrange(year, mon)[1])


def list_lessons(
    session: Session,
    *,
    actor: User,
    date: Date | None = None,
    month: str | None = None,
    start: Date | None = None,
    end: Date | None = None,
    teacher_id: int | None = None,
    class_id: int | None = None,
) -> list[tuple[Lesson, str, str, str]]:
    """课程列表，一次 JOIN 出班级名和老师名（避免每行再查两次）。

    ★ **老师恒看自己的课**：`teacher_id` 参数对老师直接忽略，
      不忽略的话老师传个别人的 id 就能翻遍全校课表。
    """
    statement = (
        select(Lesson, Class.name, User.display_name, Class.class_type)
        .join(Class, Class.id == Lesson.class_id)
        .join(User, User.id == Lesson.teacher_id)
    )

    if actor.role == Role.teacher:
        statement = statement.where(Lesson.teacher_id == actor.id)
    elif teacher_id is not None:
        statement = statement.where(Lesson.teacher_id == teacher_id)

    if class_id is not None:
        statement = statement.where(Lesson.class_id == class_id)

    # 三个日期条件是可叠加的过滤器，不是三选一 —— 叠加比「谁优先」更不容易出意外
    if date is not None:
        statement = statement.where(Lesson.lesson_date == date)
    if month:
        first, last = month_bounds(month)
        statement = statement.where(
            Lesson.lesson_date >= first, Lesson.lesson_date <= last
        )
    if start is not None:
        statement = statement.where(Lesson.lesson_date >= start)
    if end is not None:
        statement = statement.where(Lesson.lesson_date <= end)

    statement = statement.order_by(
        Lesson.lesson_date, Lesson.start_time, Lesson.id
    )
    return [tuple(row) for row in session.exec(statement).all()]


def _roster_filter(lesson: Lesson):
    """「这节课该点名的人」在 ClassStudent 上的条件。**两个分支，取并集**：

      1. `left_on IS NULL` —— **现在还在这个班**。
      2. `joined_on <= 上课日 < left_on` —— **上课那天确实在册**（老规则）。

    ★ 分支 1 是 2026-11-26 用户拍板加的。起因是他照手测流程试：先给 YDY001
      加了学生，再把课补排到前一天 11/24，详情页却说「上课当天没有在册学生」，
      老师根本没法点名。根子是**系统里的「入班日期」是点「加入」那天，
      不是真实入班日** —— 拿它当历史记录筛名单，一补排旧课就全员消失。
      他选的口径原话是「按现在在册算」。班级详情页的「在册学生」本来也是
      只看 `left_on IS NULL`，现在两处口径一致了。

    ⚠️ 分支 2 不能删：学生上完这节课之后才退班的话，那天他确实在，
       点过的名和扣过的课时都得算在他头上。只剩分支 1 的话，
       人一退班就从名单里消失，事后改考勤会把他的扣课时悄悄退回去。

    ⚠️ 代价（用户已知）：真有学生是后来才入班的，也会出现在补排的旧课名单上，
       默认「出勤」会被扣课时 —— 名字不对就手动标「请假」。
    """
    return or_(
        ClassStudent.left_on.is_(None),
        and_(
            ClassStudent.joined_on <= lesson.lesson_date,
            ClassStudent.left_on > lesson.lesson_date,
        ),
    )


def roster_at(session: Session, lesson: Lesson) -> list[Student]:
    """这节课该点名的学生。

    口径见 `_roster_filter`（现在在册 ∪ 上课当天在册）。
    完成上课按这个名单写考勤、扣课时；事后改考勤也只认这些人。
    """
    statement = (
        select(Student)
        .join(ClassStudent, ClassStudent.student_id == Student.id)
        .where(
            ClassStudent.class_id == lesson.class_id,
            _roster_filter(lesson),
        )
        .order_by(Student.id)
    )
    return list(session.exec(statement))


def lesson_roster(
    session: Session, lesson: Lesson
) -> list[tuple[Student, AttendanceStatus | None, float]]:
    """详情页的学生名单：在册学生 + 各自出勤状态 + 各自剩余课时。

    `status` 为 None 表示**还没点名**（没上过的课就是这样），
    前端据此默认高亮「出勤」。

    名单口径同 `_roster_filter`，**再多一支**：这节课已经有点名记录的人也列上。
    学生退班之后详情页照样看得到当时谁上了、什么状态 —— 那是不能丢的痕迹。
    """
    balance = balance_subquery()
    statement = (
        select(
            Student,
            Attendance.status,
            func.coalesce(balance.c.remaining_hours, 0.0),
        )
        .join(ClassStudent, ClassStudent.student_id == Student.id)
        .outerjoin(
            Attendance,
            (Attendance.lesson_id == lesson.id)
            & (Attendance.student_id == Student.id),
        )
        .outerjoin(balance, balance.c.student_id == Student.id)
        .where(
            ClassStudent.class_id == lesson.class_id,
            or_(_roster_filter(lesson), Attendance.student_id.is_not(None)),
        )
        .order_by(Student.id)
    )
    # 一个学生在同一节课最多一条考勤（ix_att_pair 唯一），所以 LEFT JOIN 不会放大行数
    return [tuple(row) for row in session.exec(statement).all()]


# ── 排课 / 改课 ────────────────────────────────────


def assert_hours_valid(hours: float | None) -> None:
    if hours is None or hours <= 0:
        raise HTTPException(status_code=_BAD_REQUEST, detail="课时必须大于 0")


def normalize_hours(hours: float | None) -> float:
    """把前端填的「时长」规整成课时数，**保留两位小数**。

    ★ 用户 2026-11-25 定的：排课时填的是「几小时几分钟」（精确到分钟），
      换算成课时是 `h + m/60`，常有除不尽的值（1 小时 50 分 = 1.8333…）。
      保留两位 → **1.83 课时**。扣课时、算工资、余额全按这个数走，
      所以余额也就落在两位小数上。

    ⚠️ 为什么不在库里另存一列「分钟数」：课时=小时数是整套账的地基
      （`amount = -lesson.hours`、工资表 `hours × rate`），加第二套口径
      迟早出现「扣的和算的对不上」。舍入只发生在这一个入口。
    """
    assert_hours_valid(hours)
    rounded = round(hours, 2)
    if rounded <= 0:
        # 1 分钟 = 0.0167 课时，舍到两位就是 0.02；再短就没法记账了
        raise HTTPException(
            status_code=_BAD_REQUEST, detail="上课时长太短了，至少要 0.02 课时"
        )
    return rounded


def get_active_teacher_or_400(session: Session, teacher_id: int) -> User:
    """任课老师必须存在且启用。

    不限制角色 —— 管理员自己带课的情况是有的，硬卡 `role == teacher` 会把
    超管本人排不进去（生产上正是这么用的）。
    """
    user = session.get(User, teacher_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=_BAD_REQUEST, detail="指定的老师不存在或已停用"
        )
    return user


def prepare_scheduling(
    session: Session, *, class_id: int, teacher_id: int, hours: float
) -> tuple[Class, User, float]:
    """排课公共校验（单节 / 连排 / 老师申请审批通过时共用）。

    返回 `(klass, teacher, hours)`，其中 hours 已由 `normalize_hours()` 舍到两位。

    ★ 老师申请排课时要在**提交**和**管理员通过**两个时刻各跑一次：
      提交时给老师即时反馈；通过时班级可能已停用、小班人数可能已经不够，
      那时不能再建课（400，申请仍挂 pending，管理员去驳回）。
    """
    klass = get_class_or_404(session, class_id)
    if not klass.is_active:
        raise HTTPException(
            status_code=_BAD_REQUEST, detail="该班级已停用，不能排课"
        )

    # ★ 小班凑够 3 人才开班（用户 2026-11-25 定）。1对1 / 1对2 不适用 ——
    #   它们本来就只收 1 / 2 个人。
    #   ⚠️ 拦的是**排课**，不是建班：班可以先建好、先挂一两个人等着凑，
    #      只是凑够之前排不了课。
    if is_small_class(klass.class_type):
        members = active_member_count(session, klass.id)
        if members < MIN_SMALL_CLASS_STUDENTS:
            raise HTTPException(
                status_code=_BAD_REQUEST,
                detail=(
                    f"这个班只有 {members} 名学生，小班要满 "
                    f"{MIN_SMALL_CLASS_STUDENTS} 人才能排课。请先把学生加进班级"
                ),
            )

    assert_hours_valid(hours)
    teacher = get_active_teacher_or_400(session, teacher_id)
    return klass, teacher, normalize_hours(hours)


def _prepare_scheduling(session: Session, payload):
    """`prepare_scheduling` 的 payload 版本 —— 连排的校验只跑一次。

    五周用的是同一个班、同一个老师、同一个时长；跑五遍还会给出五条一样的错误。
    """
    return prepare_scheduling(
        session,
        class_id=payload.class_id,
        teacher_id=payload.teacher_id,
        hours=payload.hours,
    )


def create_lesson_from_request(
    session: Session,
    *,
    class_id: int,
    teacher_id: int,
    lesson_date: Date,
    start_time,
    hours: float,
    note: str,
    created_by: int | None,
) -> Lesson:
    """排课的唯一建行入口 —— 管理员直接排、老师申请审批通过，都走这里。

    ★ `rate` **由服务端从班级快照**，参数里根本没有这个字段 ——
      让客户端传费率等于任何人都能给自己开 999 元/时，工资表当场失真。
    """
    klass, teacher, normalized_hours = prepare_scheduling(
        session, class_id=class_id, teacher_id=teacher_id, hours=hours
    )

    lesson = Lesson(
        class_id=klass.id,
        teacher_id=teacher.id,
        lesson_date=lesson_date,
        start_time=start_time,
        hours=normalized_hours,  # 分钟 → 课时，保留两位
        rate=klass.rate,  # ★ 快照：以后改班级费率不影响这节课
        note=(note or "").strip(),
        created_by=created_by,
    )
    session.add(lesson)
    return lesson


def create_lesson(session: Session, payload, actor: User) -> Lesson:
    """管理员直接排课（免审批）。"""
    return create_lesson_from_request(
        session,
        class_id=payload.class_id,
        teacher_id=payload.teacher_id,
        lesson_date=payload.date,
        start_time=payload.start_time,
        hours=payload.hours,
        note=payload.note,
        created_by=actor.id,
    )


# 连排最多几周。52 = 一年，再长就该走别的安排了（也防手滑填个 9999）。
MAX_RECURRING_WEEKS = 52


def create_recurring_lessons(
    session: Session, payload, actor: User
) -> tuple[list[Lesson], list[Date]]:
    """★ 连续排课（用户 2026-11-27 定）：从 `date` 起每 7 天一节，共 `weeks` 节。

    用户的原话：「填了 11/28 上午 9 点开始、2.5 小时的课、班级 XB001N1，
    勾了这个 checkbox、填了连续排 5 周，那从本周开始的 5 周每个周六上午 9 点都有这个班的课。」

    ⚠️ **某一周已经有「同班 + 同老师 + 同一天 + 同一开始时间」的课（没取消）就跳过**，
       日期放进 `skipped` 返回给前端说一声 —— 不跳的话一不留神就是两节重复课、
       两份课时费（用户选的「已有同样的课就跳过」）。
    ⚠️ **全有或全无**：校验不过（小班不满 3 人 / 时长非法 / 老师停用）一节都不建。
       但「跳过」不算失败，剩下几周照排。
    """
    if payload.weeks < 1 or payload.weeks > MAX_RECURRING_WEEKS:
        raise HTTPException(
            status_code=_BAD_REQUEST,
            detail=f"连续排课要排 1~{MAX_RECURRING_WEEKS} 周（收到 {payload.weeks}）",
        )

    klass, teacher, hours = _prepare_scheduling(session, payload)

    dates = [payload.date + timedelta(weeks=i) for i in range(payload.weeks)]

    taken = set(
        session.exec(
            select(Lesson.lesson_date).where(
                Lesson.class_id == klass.id,
                Lesson.teacher_id == teacher.id,
                Lesson.start_time == payload.start_time,
                Lesson.lesson_date.in_(dates),
                # 已取消的课不占这个时段，跟时间轴的冲突判断同一口径
                Lesson.status != LessonStatus.cancelled,
            )
        ).all()
    )

    note = (payload.note or "").strip()
    created: list[Lesson] = []
    skipped: list[Date] = []
    for day in dates:
        if day in taken:
            skipped.append(day)
            continue
        lesson = Lesson(
            class_id=klass.id,
            teacher_id=teacher.id,
            lesson_date=day,
            start_time=payload.start_time,
            hours=hours,
            rate=klass.rate,
            note=note,
            created_by=actor.id,
        )
        session.add(lesson)
        created.append(lesson)
    return created, skipped


def assert_scheduled(lesson: Lesson, action: str) -> None:
    """只有「已排课」的课能改。

    ⚠️ 已完成的课改 `hours` 会让 `lessons.hours` 和已经写下的 consume 流水
    （金额是 -旧 hours）对不上，账就烂了。要改就取消重排。
    """
    if lesson.status != LessonStatus.scheduled:
        raise HTTPException(
            status_code=_CONFLICT, detail=f"只有「已排课」的课程能{action}"
        )


def assert_deletable(lesson: Lesson) -> None:
    """「已排课」和「已取消」的课能真删，**上过的（已完成）不能**。

    ★ 2026-11-26 用户定的：**已取消的课也允许删**（原来只有已排课能删）。
      起因是生产冒烟 J4p 收尾走进死胡同：课上完 → 取消（课时已退回）→
      课还挂在班上 → 班级永远删不掉（有课程记录的班不许删）。
      取消时 `consume` 流水已经删干净了，剩下只是考勤痕迹，删课把它一起带走就是。

    ⚠️ 已完成的课仍然不许删：那节课的课时费和扣课时都记在流水上，
       删了工资表就对不上账。要撤销请先「取消」（会退还课时），再删。
    """
    if lesson.status == LessonStatus.completed:
        raise HTTPException(
            status_code=_CONFLICT,
            detail="上过的课不能删除，只能先取消（取消会把课时退回去）",
        )


def delete_lesson(session: Session, lesson: Lesson) -> None:
    """真删 —— 「已排课」和「已取消」的课（见 `assert_deletable`）。

    排过但没上过的课不可能有 consume 流水（`scheduled` 这个状态就保证了），
    取消过的课在 `cancel_lesson` 里已经把 consume 流水删掉了。这里再兜一次：
    SQLite 的 rowid 会**复用**，孤儿流水会挂在下一节捡到同一个 id 的课上，
    `uq_consume_once` 就会把那节课的正常扣课时挡掉，还不报错。

    ⚠️ 但**可能挂着一条待审批的改期申请** —— 那个必须手工清掉，
       原因和下面的考勤一样：`approvals.target_id` 不是声明外键，
       而 SQLite 的 `INTEGER PRIMARY KEY`（rowid 别名，DDL 里没有 AUTOINCREMENT）
       会**复用**刚被删掉的那个 id。留着悬空审批的后果是：
       下一节新建的课正好捡到同一个 id，管理员在待办里对着一节毫不相干的课点「通过」，
       把它的时间改掉 —— 而且没人看得出来。
    """
    assert_deletable(lesson)

    session.execute(
        sa_delete(Approval).where(Approval.target_id == lesson.id)
    )
    session.execute(
        sa_delete(Attendance).where(Attendance.lesson_id == lesson.id)
    )
    session.execute(
        sa_delete(HourTransaction).where(HourTransaction.lesson_id == lesson.id)
    )
    session.delete(lesson)


def update_lesson(session: Session, lesson: Lesson, payload) -> Lesson:
    """管理员直改，免审批。

    **不收 `rate`，也不允许改 `class_id`** —— 换班就是取消重排，
    否则「费率快照算谁的」就说不清了。
    """
    assert_scheduled(lesson, "修改")

    if payload.teacher_id is not None:
        lesson.teacher_id = get_active_teacher_or_400(
            session, payload.teacher_id
        ).id

    if payload.date is not None:
        lesson.lesson_date = payload.date
    if payload.start_time is not None:
        lesson.start_time = payload.start_time
    if payload.hours is not None:
        lesson.hours = normalize_hours(payload.hours)
    if payload.note is not None:
        lesson.note = payload.note.strip()

    lesson.updated_at = utcnow()
    session.add(lesson)
    return lesson


# ── ★ 完成课程 ─────────────────────────────────────


def _resolve_attendance_items(
    items, allowed_ids: set[int]
) -> dict[int, AttendanceStatus]:
    """把请求里的 `items` 翻译成 `{student_id: status}`。**全有或全无**。

    有一个 student_id 不在名单里就 400，一个都不写 —— 部分成功会让调用方
    不知道该不该重试，而重试会重复扣课时（钱的事，宁可全失败）。
    """
    resolved: dict[int, AttendanceStatus] = {}
    unknown: list[int] = []

    for item in items or []:
        if item.student_id not in allowed_ids:
            unknown.append(item.student_id)
        else:
            resolved[item.student_id] = item.status

    if unknown:
        raise HTTPException(
            status_code=_BAD_REQUEST,
            detail="这些学生不在本节课的名单里："
            + "、".join(str(i) for i in dict.fromkeys(unknown)),
        )
    return resolved


def assert_attendance_uniform(
    klass: Class, statuses: dict[int, AttendanceStatus]
) -> None:
    """1对2 的课，全班的考勤必须一样（用户 2026-11-25 定）。

    「要么都来，要么都不来」—— 一个出勤另一个就不能是请假 / 缺勤。

    ⚠️ 校验的是**最终状态**（含没传、默认成「出勤」的那些），不是只校验这次传的：
       只传了一半同样能造出「一个出勤一个请假」。
    ⚠️ 放在扣课时之前 —— 混合考勤一旦落库，1对2「只有出勤才扣」就会算出
       一个扣一个不扣，而这是用户明说不要的情况。
    """
    if not requires_uniform_attendance(klass.class_type):
        return
    if len(set(statuses.values())) > 1:
        raise HTTPException(
            status_code=_BAD_REQUEST,
            detail=f"{klass.class_type} 的课考勤要统一：要么都来，要么都不来。请把全班改成一样的",
        )


def assert_content_present(content: str | None) -> str:
    """上课内容必填（用户 2026-10-05 定的）。strip 之后判，纯空格不算填。"""
    text = (content or "").strip()
    if not text:
        raise HTTPException(
            status_code=_BAD_REQUEST, detail="请填写上课内容（这节课上到哪里了）"
        )
    return text


def charged_student_ids(
    klass: Class,
    students: list[Student],
    statuses: dict[int, AttendanceStatus],
) -> set[int]:
    """★ 按班型决定这节课该扣谁。

    - **1对1**：只有出勤（`present`）的才扣。没来这节课就没上，收钱没道理。
    - **其他班型**（含认不出的自定义类型）：**全员**，跟来没来无关。
      请假也占着时段和老师，小班照收。

    ⚠️ 这是 2026-10-05 用户改的口径，**推翻了原来「三种状态都扣」那条**。
       规则本体在 `core/class_rules.charges_only_present`，这里只负责套用。
    """
    if charges_only_present(klass.class_type):
        return {
            s.id
            for s in students
            if statuses.get(s.id, AttendanceStatus.present)
            == AttendanceStatus.present
        }
    return {s.id for s in students}


def assert_balances_sufficient(
    session: Session,
    lesson: Lesson,
    charge_ids: set[int],
    students: list[Student],
) -> None:
    """★ 课时不够就**整节课失败**，把是谁列出来。

    用户 2026-10-05 选的：**不**允许扣成负数（原来那套「余额可以为负」只留给
    手工 `adjust` 纠错用）。课时是预交的学费，欠费了不该由系统默默兜着 ——
    老师看到提示后先充值再上课。

    ⚠️ 全有或全无，和系统里其他批量操作一个道理：部分成功会让老师不知道该不该
       重试，而重试会重复扣课时。
    """
    by_id = {s.id: s for s in students}
    short: list[str] = []

    for student_id in sorted(charge_ids):
        balance = get_balance(session, student_id)
        if balance < lesson.hours:
            student = by_id.get(student_id)
            name = student.name if student else f"#{student_id}"
            short.append(f"{name}（剩 {balance:g}，需要 {lesson.hours:g}）")

    if short:
        raise HTTPException(
            status_code=_BAD_REQUEST,
            detail="课时不足，无法完成上课：" + "、".join(short) + "。请先充值。",
        )


def consume_student_ids(session: Session, lesson_id: int) -> set[int]:
    """这节课**现在**挂着 consume 流水的人。"""
    return set(
        session.exec(
            select(HourTransaction.student_id).where(
                HourTransaction.lesson_id == lesson_id,
                HourTransaction.type == TxnType.consume,
            )
        ).all()
    )


def complete_lesson(session: Session, lesson: Lesson, items, content, actor: User) -> None:
    """★ 完成上课 —— 扣课时的唯一入口。

    一个事务里做完几件事（不 commit，由 router 落库）：

      1. 校验状态是 scheduled（否则 409，防重复点）+ 不能是**未来日期**（否则 400）
      2. 查这节课该点名的学生（现在在册 ∪ 上课当天在册，见 `_roster_filter`）
      3. 记考勤（items 里给的用给的，没给的默认「出勤」）
      4. ★ 按班型算出该扣谁（1对1 只有出勤的扣，其他全员扣）
      5. ★ 课时不够就整节课失败，一个人都不写
      6. 该扣的每人写一条 consume 流水，amount = -lesson.hours
      7. 记下上课内容（必填）
    """
    if lesson.status != LessonStatus.scheduled:
        raise HTTPException(
            status_code=_CONFLICT, detail="该课程已完成或已取消，不能重复完成"
        )

    # ★ 2026-10-29 用户定的：**还没到的课不能做考勤**（当天和之前才行）。
    #   人还没上课，点名、扣课时都是凭空记账。要改时间请走「申请改期」。
    #   ⚠️ 400 而不是 409：课的状态没毛病（确实是 scheduled），是「现在不能做这件事」，
    #      跟「课时不够」同一个档位。管理员也一样拦 —— 提前把课上完对谁都没意义。
    #   ⚠️ 用 today_cn() 而不是 date.today()：服务器是 UTC，早上 8 点前会算成昨天。
    if lesson.lesson_date > today_cn():
        raise HTTPException(
            status_code=_BAD_REQUEST,
            detail="还没到上课那天，不能做考勤。要改时间请用「申请改期」",
        )

    text = assert_content_present(content)

    klass = get_class_or_404(session, lesson.class_id)
    students = roster_at(session, lesson)
    statuses = {
        s.id: AttendanceStatus.present for s in students
    } | _resolve_attendance_items(items, {s.id for s in students})

    assert_attendance_uniform(klass, statuses)

    charge_ids = charged_student_ids(klass, students, statuses)
    assert_balances_sufficient(session, lesson, charge_ids, students)

    for student in students:
        session.add(
            Attendance(
                lesson_id=lesson.id,
                student_id=student.id,
                status=statuses[student.id],
                recorded_by=actor.id,
                recorded_at=utcnow(),
            )
        )
        if student.id in charge_ids:
            session.add(
                HourTransaction(
                    student_id=student.id,
                    type=TxnType.consume,
                    amount=-lesson.hours,  # ★ 课时就是小时数，不存在两套换算
                    lesson_id=lesson.id,
                    created_by=actor.id,
                )
            )

    lesson.content = text
    lesson.status = LessonStatus.completed
    lesson.updated_at = utcnow()
    session.add(lesson)


# ── 取消 ──────────────────────────────────────────


def cancel_lesson(session: Session, lesson: Lesson) -> None:
    """取消课程 —— 全系统唯一「不扣课时」的情况。

    已经完成过的课才取消（事后发现不该上），要把扣掉的课时**原样退回**，
    所以删掉这节课产生的 consume 流水。

    ⚠️ **考勤行刻意保留**：那是「本来安排了，后来取消了」的痕迹。
       删了就看不出这节课原本要给谁上。
    """
    if lesson.status == LessonStatus.cancelled:
        raise HTTPException(status_code=_CONFLICT, detail="该课程已经取消")

    session.execute(
        sa_delete(HourTransaction).where(
            HourTransaction.lesson_id == lesson.id,
            HourTransaction.type == TxnType.consume,
        )
    )

    lesson.status = LessonStatus.cancelled
    lesson.updated_at = utcnow()
    session.add(lesson)


# ── 事后改考勤 ─────────────────────────────────────


def submit_attendance(session: Session, lesson: Lesson, items, content, actor: User) -> None:
    """提交 / 修改考勤，**并把课时跟着重算**。

    正常流程里考勤是**跟着「完成上课」一起提交的**（老师勾完点一次，见
    `complete_lesson`）。这个接口是事后补改用的：当时点错了，
    或者补录一张假条。

    只允许改**已完成**的课：还没上过的课没得点名（先完成上课），
    已取消的课点名也没有意义。

    ★ 2026-10-05 用户定的：**考勤一改，课时跟着重算**。理由是 1对1 改成
      「只有出勤才扣」之后，如果事后把出勤改成请假却不退课时，老师点错一次
      就会静默多收学生的钱，而账面上看不出来。

    ⚠️ 做法是**只动差额**（该扣而没扣的补上、不该扣而扣了的删掉），
       不是「全删了重建」—— 重建会把原有流水的 `created_at` 抹掉，
       审计痕迹就没了。
    """
    if lesson.status != LessonStatus.completed:
        raise HTTPException(
            status_code=_CONFLICT,
            detail="只有已完成课程的考勤可以修改，请先完成上课",
        )

    if not items and content is None:
        raise HTTPException(
            status_code=_BAD_REQUEST, detail="请至少提交一名学生的考勤"
        )

    students = roster_at(session, lesson)
    allowed_ids = {s.id for s in students}
    statuses = _resolve_attendance_items(items, allowed_ids)

    existing = {
        row.student_id: row
        for row in session.exec(
            select(Attendance).where(Attendance.lesson_id == lesson.id)
        ).all()
    }

    for student_id, attendance_status in statuses.items():
        row = existing.get(student_id)
        if row is None:
            # 完成课程时给全员都写过，正常走不到这里；兜一下手动改库造成的缺口
            row = Attendance(lesson_id=lesson.id, student_id=student_id)
        row.status = attendance_status
        row.recorded_by = actor.id
        row.recorded_at = utcnow()
        session.add(row)
        existing[student_id] = row

    if content is not None:
        lesson.content = assert_content_present(content)

    # ── 按最终的考勤状态重算这一节课该扣谁 ──
    # 先铺一层「全员出勤」的底，再让库里的实际状态覆盖它，最后让本次提交覆盖
    final_status: dict[int, AttendanceStatus] = {
        s.id: AttendanceStatus.present for s in students
    }
    for student_id, row in existing.items():
        if student_id in allowed_ids:
            final_status[student_id] = row.status
    final_status |= statuses

    klass = get_class_or_404(session, lesson.class_id)
    assert_attendance_uniform(klass, final_status)
    should_charge = charged_student_ids(klass, students, final_status)
    charged_now = consume_student_ids(session, lesson.id)

    to_add = should_charge - charged_now
    to_remove = charged_now - should_charge

    # 补扣之前先查余额：退课时不用查（钱是往回升的），补扣才可能不够
    assert_balances_sufficient(session, lesson, to_add, students)

    if to_remove:
        session.execute(
            sa_delete(HourTransaction).where(
                HourTransaction.lesson_id == lesson.id,
                HourTransaction.type == TxnType.consume,
                HourTransaction.student_id.in_(to_remove),
            )
        )

    for student_id in sorted(to_add):
        session.add(
            HourTransaction(
                student_id=student_id,
                type=TxnType.consume,
                amount=-lesson.hours,
                lesson_id=lesson.id,
                created_by=actor.id,
            )
        )

    lesson.updated_at = utcnow()
    session.add(lesson)
