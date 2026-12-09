"""审批 —— 目前有两种：老师「申请改期」和「申请排课」。

原始需求（`docs/2026-09-17-需求讨论记录-课程管理系统.md:116`）：

> 如果某节课既定时间有变化的话，可以修改时间，并提交管理员审批（任意一个管理员即可）。
> 如果管理员自己修改就直接通过。虽然这个审批只是走个流程，但是好歹让管理员知情也能负担责任吧。

2026-12-09 试运行反馈又加了一种：**老师排课也要管理员批**（见 `docs/试运行反馈.md` F1）。
两条路的共同点是「老师提申请 → 管理员通过才生效」，所以共用这张表和这套
读模型；区别只在通过时做什么：

| type | target_id | 通过时做什么 |
|---|---|---|
| `lesson_reschedule` | 已存在的 `lessons.id` | 改那节课的日期 / 开始时间 |
| `lesson_create` | **0**（哨兵，还没有课） | **新建一节课** |

所以**这里刻意做得很轻**：一条待办 + 通过 / 驳回两个按钮。管理员自己改期 / 排课
仍然走 `PATCH /lessons/{id}` 和 `POST /lessons`，直接生效、不产生待办 ——
审批只拦老师这一侧。

⚠️ 与别的 service 相同的约定：**这里不 commit**。`approve()` 要同时改
   `lessons` 和 `approvals` 两张表，正因为不 commit，它们天然在同一个事务里 ——
   中途抛错整体回滚，不会出现「课改了、审批还挂着 pending」。

⚠️ `Approval.target_id` **不是声明外键**（见 `models.Approval`），所以：
   - 读模型一律 `outerjoin`，课被删了也要能出行（对 None 已兜底）
   - ★ 删课时必须手工清掉审批行 —— 见 `services/lessons.delete_lesson()`，
     SQLite 会复用被删掉的 rowid，悬空的审批可能挂到一节毫不相干的新课上
   - `lesson_create` 用 `target_id = 0`：lesson 的 rowid 从 1 开始，
     0 永远不会撞上真实课程；它本来也不需要指向一节课，是「还没建」的申请
"""

import json
from dataclasses import dataclass
from datetime import date as Date
from datetime import time as Time

from fastapi import HTTPException, status
from sqlalchemy.orm import aliased
from sqlmodel import Session, select

from app.models import (
    Approval,
    ApprovalStatus,
    Class,
    Lesson,
    LessonStatus,
    User,
    utcnow,
)
from app.schemas import ApprovalRead
from app.services import lessons as lesson_service
from app.services.lessons import assert_scheduled

_BAD_REQUEST = status.HTTP_400_BAD_REQUEST
_FORBIDDEN = status.HTTP_403_FORBIDDEN
_NOT_FOUND = status.HTTP_404_NOT_FOUND
_CONFLICT = status.HTTP_409_CONFLICT
# payload 是我们自己写的，读不出来说明库里那条真的坏了。**不能静默吞掉** ——
# 吞掉会让管理员对着一份「空的」申请点通过，课被改了却看不出改了什么。
_INTERNAL = status.HTTP_500_INTERNAL_SERVER_ERROR

# 目前两种。做成常量而不是散在各处的字面量，将来加「销假」之类好找。
TYPE_RESCHEDULE = "lesson_reschedule"
TYPE_CREATE_LESSON = "lesson_create"

# `lesson_create` 还没有真实的课，用 0 当 target_id 哨兵。
# ⚠️ SQLite 的 rowid 从 1 开始，0 不会撞上任何真实课程。
CREATE_TARGET_ID = 0


@dataclass(frozen=True)
class LessonRequest:
    """`lesson_create` 的 payload，摊平成类型化字段。"""

    class_id: int
    class_name: str
    class_type: str
    teacher_id: int
    teacher_name: str
    date: Date
    start_time: Time
    hours: float
    note: str
    reason: str


# ── payload ★ 只由本模块写、只由本模块读 ─────────────
# 存 JSON 文本而不是拆三列，是为了将来加别的审批类型时不用改表。


def dump_reschedule(new_date: Date, new_start_time: Time, reason: str) -> str:
    """存 `{"date": "YYYY-MM-DD", "start_time": "HH:MM:SS", "reason": "..."}`。

    `ensure_ascii=False`：中文原因直接存原文，`sqlite3` 里 `.schema` / `select`
    一眼看得懂，排查问题时不用先 `json.loads` 再解码。
    """
    return json.dumps(
        {
            "date": new_date.isoformat(),
            "start_time": new_start_time.isoformat(),
            "reason": reason,
        },
        ensure_ascii=False,
    )


def parse_reschedule(payload: str) -> tuple[Date, Time, str]:
    """`dump_reschedule` 的逆操作 → (新日期, 新时间, 理由)。

    解析失败 → **500**（不是 400）：请求没毛病，是库里那条数据坏了。
    """
    try:
        data = json.loads(payload)
        return (
            Date.fromisoformat(data["date"]),
            Time.fromisoformat(data["start_time"]),
            str(data.get("reason") or ""),
        )
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise HTTPException(
            status_code=_INTERNAL, detail="审批数据损坏，请联系管理员"
        ) from exc


def dump_lesson_request(request: LessonRequest) -> str:
    """`lesson_create` 的 payload。

    ★ 把 `class_name` / `teacher_name` **快照**进 payload：管理员在待办里看到的
      永远是「申请时那个班、那个老师」，就算之后班级改了名也能看懂当时申请的是什么。
      通过时仍然按 `class_id` 重新查库、重新校验，快照只用于显示。
    """
    return json.dumps(
        {
            "class_id": request.class_id,
            "class_name": request.class_name,
            "class_type": request.class_type,
            "teacher_id": request.teacher_id,
            "teacher_name": request.teacher_name,
            "date": request.date.isoformat(),
            "start_time": request.start_time.isoformat(),
            "hours": request.hours,
            "note": request.note,
            "reason": request.reason,
        },
        ensure_ascii=False,
    )


def parse_lesson_request(payload: str) -> LessonRequest:
    """`dump_lesson_request` 的逆操作。解析失败同样 **500 不吞**。"""
    try:
        data = json.loads(payload)
        return LessonRequest(
            class_id=int(data["class_id"]),
            class_name=str(data.get("class_name") or ""),
            class_type=str(data.get("class_type") or ""),
            teacher_id=int(data["teacher_id"]),
            teacher_name=str(data.get("teacher_name") or ""),
            date=Date.fromisoformat(data["date"]),
            start_time=Time.fromisoformat(data["start_time"]),
            hours=float(data["hours"]),
            note=str(data.get("note") or ""),
            reason=str(data.get("reason") or ""),
        )
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise HTTPException(
            status_code=_INTERNAL, detail="审批数据损坏，请联系管理员"
        ) from exc


# ── 查 ────────────────────────────────────────────


def get_approval_or_404(session: Session, approval_id: int) -> Approval:
    approval = session.get(Approval, approval_id)
    if approval is None:
        raise HTTPException(status_code=_NOT_FOUND, detail="审批记录不存在")
    return approval


def assert_pending(approval: Approval) -> None:
    """只有 pending 的申请能撤回 / 通过 / 驳回。

    409 而不是 400 —— 跟课程生命周期一致（「资源当前状态不允许这个操作」），
    ⚠️ **不要**照抄班级 / 学生那种「已经是停用状态」的 400。

    这是防连点的最后一道：管理员开了两个标签页，第一个点通过了，
    第二个再点就会撞上它，而不是把一节已经改过期的课又改一次。
    """
    if approval.status != ApprovalStatus.pending:
        raise HTTPException(
            status_code=_CONFLICT, detail="该申请已处理，请刷新后重试"
        )


def find_pending_for_lesson(session: Session, lesson_id: int) -> Approval | None:
    """这节课有没有还挂着的申请。用来挡住重复提交。"""
    return session.exec(
        select(Approval).where(
            Approval.target_id == lesson_id,
            Approval.type == TYPE_RESCHEDULE,
            Approval.status == ApprovalStatus.pending,
        )
    ).first()


# ── 写 ────────────────────────────────────────────


def create_reschedule(session: Session, lesson: Lesson, payload, actor: User) -> Approval:
    """老师提一条改期申请。★ **课程时间当场不动**，等管理员通过才改。

    老师只能给自己的课提 —— 那道槛在 router（`assert_can_access`），
    跟完成上课走的是同一个入口。
    """
    assert_scheduled(lesson, "申请改期")

    reason = (payload.reason or "").strip()
    if not reason:
        # 表单上必填是 422（字段缺失），这里是「填了一串空格」—— 前端 trim 过，
        # 但接口不能指望前端。没有理由的申请就只是盖个章，那这套审批白做了。
        raise HTTPException(status_code=_BAD_REQUEST, detail="请填写改期理由")

    if find_pending_for_lesson(session, lesson.id) is not None:
        # 400 而不是 409：这是「你这次请求不合法」（同一节课不能挂两条），
        # 不是「这条申请的状态不对」。提示里告诉老师下一步该干什么。
        raise HTTPException(
            status_code=_BAD_REQUEST,
            detail="该课程已有待审批的改期申请，请先撤回后再提交",
        )

    approval = Approval(
        type=TYPE_RESCHEDULE,
        target_id=lesson.id,
        payload=dump_reschedule(payload.date, payload.start_time, reason),
        status=ApprovalStatus.pending,
        requested_by=actor.id,
    )
    session.add(approval)
    return approval


def _find_exact_lesson(
    session: Session,
    *,
    class_id: int,
    teacher_id: int,
    date: Date,
    start_time: Time,
) -> Lesson | None:
    """「同班 + 同老师 + 同一天 + 同一开始时间」已经有一节没取消的课。

    跟连排的跳过判据同一个口径（`create_recurring_lessons`）：
    同一节课不能被排两遍，否则就是两份课时费。已取消的课不占这个时段。
    """
    return session.exec(
        select(Lesson).where(
            Lesson.class_id == class_id,
            Lesson.teacher_id == teacher_id,
            Lesson.lesson_date == date,
            Lesson.start_time == start_time,
            Lesson.status != LessonStatus.cancelled,
        )
    ).first()


def _find_pending_create(
    session: Session,
    *,
    requested_by: int,
    class_id: int,
    date: Date,
    start_time: Time,
) -> Approval | None:
    """同一老师、同班、同一天、同一开始时间，已经有一条待审批的排课申请没有。

    ⚠️ 必须拦：老师双击提交 / 网络重试会造出两条一模一样的 pending，
       管理员要是都点了通过，就是两节重复课、两份课时费。
       这里按 payload 里的字段比，不依赖 target_id（create 的 target_id 恒为 0）。
    """
    pending = session.exec(
        select(Approval).where(
            Approval.type == TYPE_CREATE_LESSON,
            Approval.requested_by == requested_by,
            Approval.status == ApprovalStatus.pending,
        )
    ).all()
    for row in pending:
        request = parse_lesson_request(row.payload)
        if (
            request.class_id == class_id
            and request.date == date
            and request.start_time == start_time
        ):
            return row
    return None


def create_lesson_request(session: Session, payload, actor: User) -> Approval:
    """老师提一条排课申请。★ **不建课**，只写一条 pending。

    老师只能给自己排 —— `teacher_id` 在 schema 里根本没有，这里直接取 `actor.id`。
    要给别的老师排课，让管理员用 `POST /lessons`（免审批）。

    ⚠️ 提交时就跑一遍排课校验（班级启用 / 小班满 3 人 / 时长合法 / 老师启用），
       让老师当场知道这节排不了；管理员通过时**还会再校验一次** ——
       申请挂着的期间班级可能停用了、学生可能退班了。
    """
    reason = (payload.reason or "").strip()
    if not reason:
        # 表单上必填是 422；这里是「填了一串空格」—— 接口不能指望前端。
        raise HTTPException(status_code=_BAD_REQUEST, detail="请填写排课理由")

    klass, teacher, hours = lesson_service.prepare_scheduling(
        session,
        class_id=payload.class_id,
        teacher_id=actor.id,
        hours=payload.hours,
    )

    if (
        _find_exact_lesson(
            session,
            class_id=klass.id,
            teacher_id=teacher.id,
            date=payload.date,
            start_time=payload.start_time,
        )
        is not None
    ):
        raise HTTPException(
            status_code=_BAD_REQUEST,
            detail="这个班这个时间已经有课了，不用重复申请",
        )

    if _find_pending_create(
        session,
        requested_by=actor.id,
        class_id=klass.id,
        date=payload.date,
        start_time=payload.start_time,
    ) is not None:
        raise HTTPException(
            status_code=_BAD_REQUEST,
            detail="这节课已经有一条待审批的排课申请，请等管理员处理或先撤回",
        )

    request = LessonRequest(
        class_id=klass.id,
        class_name=klass.name,
        class_type=klass.class_type,
        teacher_id=teacher.id,
        teacher_name=teacher.display_name,
        date=payload.date,
        start_time=payload.start_time,
        hours=hours,  # 已经舍到两位，审批页显示的就是最终会落库的数
        note=(payload.note or "").strip(),
        reason=reason,
    )
    approval = Approval(
        type=TYPE_CREATE_LESSON,
        target_id=CREATE_TARGET_ID,
        payload=dump_lesson_request(request),
        status=ApprovalStatus.pending,
        requested_by=actor.id,
    )
    session.add(approval)
    return approval


def approve(session: Session, approval: Approval, actor: User) -> Lesson:
    """通过 → 按类型落地，并留痕。

    - `lesson_create`：**真的建一节课**（费率仍从班级快照）
    - `lesson_reschedule`：把那节课的日期 / 开始时间改掉

    两种都要 `assert_pending`；改期还要再做一次 `assert_scheduled`：

    ★ **这里是第二次 `assert_scheduled`**：审批挂着的这段时间里，
      这节课可能已经被完成（老师上完了）或取消（管理员取消了）。
      那种情况下再改它的日期，等于改一节已经扣过课时、工资表上已有记录的课。
      ⚠️ 「通过前课被完成 → 409」这条测试就是冲着这一行来的，别删。

    `hours` / `rate` / `class_id` / `teacher_id` 一概不碰 —— 改期 payload 里就没有它们。
    """
    assert_pending(approval)

    if approval.type == TYPE_CREATE_LESSON:
        return _approve_create(session, approval, actor)

    lesson = session.get(Lesson, approval.target_id)
    if lesson is None:
        # target_id 不是外键，课可能已经被真删了（带 pending 的课删掉时审批行会一并清掉，
        # 但历史数据 / 并发下仍可能撞上）。给 404 让人去驳回，别 500。
        raise HTTPException(
            status_code=_NOT_FOUND, detail="课程不存在，可能已被删除"
        )

    assert_scheduled(lesson, "改期")

    new_date, new_start_time, _reason = parse_reschedule(approval.payload)

    lesson.lesson_date = new_date
    lesson.start_time = new_start_time
    lesson.updated_at = utcnow()

    approval.status = ApprovalStatus.approved
    approval.reviewed_by = actor.id
    approval.reviewed_at = utcnow()

    session.add(lesson)
    session.add(approval)
    return lesson


def _approve_create(session: Session, approval: Approval, actor: User) -> Lesson:
    """通过排课申请 → 真正建课。

    ★ **通过时再跑一次 `prepare_scheduling`**：申请挂着的期间班级可能停用、
      小班人数可能掉到 3 以下、老师可能被停用。那时不能建课 —— 400，
      申请保持 pending，管理员据此去驳回（不会静默建出一节违规的课）。

    `created_by` 记**申请人**（老师），不是审批的管理员 —— 这节课是谁提出来的，
      以后翻课表时更有用；谁批的看 `reviewed_by`。
    """
    request = parse_lesson_request(approval.payload)

    # ★ 申请挂着的期间，管理员可能已经手动排了同一节 —— 再通过就是重复课。
    #   400 而不是静默跳过：管理员得知道这条申请没用了，去驳回。
    if (
        _find_exact_lesson(
            session,
            class_id=request.class_id,
            teacher_id=request.teacher_id,
            date=request.date,
            start_time=request.start_time,
        )
        is not None
    ):
        raise HTTPException(
            status_code=_BAD_REQUEST,
            detail="这个班这个时间已经有课了（可能已被管理员排过），请驳回这条申请",
        )

    lesson = lesson_service.create_lesson_from_request(
        session,
        class_id=request.class_id,
        teacher_id=request.teacher_id,
        lesson_date=request.date,
        start_time=request.start_time,
        hours=request.hours,
        note=request.note,
        created_by=approval.requested_by,
    )

    approval.status = ApprovalStatus.approved
    approval.reviewed_by = actor.id
    approval.reviewed_at = utcnow()
    session.add(approval)
    return lesson


def reject(session: Session, approval: Approval, reason: str | None, actor: User) -> None:
    """驳回 → **课的时间一动不动**，只记一笔。

    理由选填（用户 2026-10-10 定的）。空串 / 全空格一律存 `None` ——
    库里只有「有理由」和「没理由」两种，不用在显示时再判一次 `strip()`。
    """
    assert_pending(approval)

    approval.status = ApprovalStatus.rejected
    approval.reject_reason = (reason or "").strip() or None
    approval.reviewed_by = actor.id
    approval.reviewed_at = utcnow()
    session.add(approval)


def withdraw(session: Session, approval: Approval, actor: User) -> None:
    """老师撤回自己提的申请 —— 撤完就能重新提（旧那条留在库里，状态 withdrawn）。

    先判归属再判状态：别人的申请，不管什么状态都不该让他知道能不能撤。
    """
    if approval.requested_by != actor.id:
        raise HTTPException(
            status_code=_FORBIDDEN, detail="只能撤回自己提交的申请"
        )
    assert_pending(approval)

    approval.status = ApprovalStatus.withdrawn
    session.add(approval)


# ── 读模型 ─────────────────────────────────────────
# ★ **一条 JOIN 出全部**：班级名 / 老师名 / 申请人 / 审批人四个都要，
#   列表页二十来行，一行行再查四次就是 80 次查询。
#   ⚠️ 一律 `outerjoin`：`target_id` 不是声明外键，课被删了那行也得能出得来
#   （`ApprovalRead` 对缺失已兜底成 None / ""）。

_teacher = aliased(User)
_requester = aliased(User)
_reviewer = aliased(User)


def _read_statement():
    return (
        select(
            Approval.id,
            Approval.type,
            Approval.target_id,
            Approval.status,
            Approval.payload,
            Approval.requested_by,
            Approval.requested_at,
            Approval.reviewed_by,
            Approval.reviewed_at,
            Approval.reject_reason,
            Lesson.class_id,
            Lesson.lesson_date,
            Lesson.start_time,
            Class.name,
            Class.class_type,
            Lesson.teacher_id,
            _teacher.display_name,
            _requester.display_name,
            _reviewer.display_name,
        )
        # 显式点出主表：select() 的列来自四张表，不写 select_from 的话
        # SQLAlchemy 猜不出该从哪张表往外 JOIN。
        .select_from(Approval)
        .outerjoin(Lesson, Lesson.id == Approval.target_id)
        .outerjoin(Class, Class.id == Lesson.class_id)
        .outerjoin(_teacher, _teacher.id == Lesson.teacher_id)
        .outerjoin(_requester, _requester.id == Approval.requested_by)
        .outerjoin(_reviewer, _reviewer.id == Approval.reviewed_by)
    )


def _to_read(row) -> ApprovalRead:
    (
        approval_id, type_, target_id, approval_status, payload,
        requested_by, requested_at, reviewed_by, reviewed_at, reject_reason,
        class_id, lesson_date, lesson_start_time, class_name, class_type,
        teacher_id, teacher_name, requester_name, reviewer_name,
    ) = row

    # 解析失败会 500 —— 刻意不吞（见 parse_* 的说明）。
    if type_ == TYPE_CREATE_LESSON:
        request = parse_lesson_request(payload)
        return ApprovalRead(
            id=approval_id,
            type=type_,
            target_id=target_id,
            status=approval_status,
            new_date=request.date,
            new_start_time=request.start_time,
            reason=request.reason,
            hours=request.hours,
            note=request.note,
            # 还没有真实的课，这几项取 payload 里的快照（JOIN 出来的全是 None）
            class_id=request.class_id,
            class_name=request.class_name,
            class_type=request.class_type,
            teacher_id=request.teacher_id,
            teacher_name=request.teacher_name,
            lesson_date=None,
            lesson_start_time=None,
            requested_by=requested_by,
            requested_by_name=requester_name or "",
            requested_at=requested_at,
            reviewed_by=reviewed_by,
            reviewed_by_name=reviewer_name,
            reviewed_at=reviewed_at,
            reject_reason=reject_reason,
        )

    new_date, new_start_time, reason = parse_reschedule(payload)

    return ApprovalRead(
        id=approval_id,
        type=type_,
        target_id=target_id,
        status=approval_status,
        new_date=new_date,
        new_start_time=new_start_time,
        reason=reason,
        class_id=class_id,
        class_name=class_name or "",
        class_type=class_type or "",
        teacher_id=teacher_id,
        teacher_name=teacher_name or "",
        lesson_date=lesson_date,
        lesson_start_time=lesson_start_time,
        requested_by=requested_by,
        requested_by_name=requester_name or "",
        requested_at=requested_at,
        reviewed_by=reviewed_by,
        reviewed_by_name=reviewer_name,
        reviewed_at=reviewed_at,
        reject_reason=reject_reason,
    )


def list_approvals(
    session: Session,
    *,
    status_filter: ApprovalStatus = ApprovalStatus.pending,
) -> list[ApprovalRead]:
    """某状态的审批列表。

    ⚠️ 排序按 **id 升序**（先提的排前面）而不是时间倒序：这是一份**待办**，
       老的申请不该被新申请压到屏幕外面去 —— 那正是最该先处理的那条。
       （id 单调递增，同一秒提交的两条也有确定顺序。）
    """
    statement = (
        _read_statement()
        .where(Approval.status == status_filter)
        .order_by(Approval.id)
    )
    return [_to_read(row) for row in session.exec(statement).all()]


def list_by_requester(session: Session, user_id: int) -> list[ApprovalRead]:
    """某个老师提过的**全部**申请（任何状态），新的在前。

    「我的」页那个入口用它。课程详情页只带**最近一条** —— 提交过两次之后，
    前一条（比如被撤回的那条）就看不见了（用户 2026-10-29 报的）。
    数据一直在库里，这里只是给它一个能列出来的地方。

    ⚠️ 按 **`id desc`**（新的在上），跟 `latest_for_lesson` 一个口径。
       只有管理员那份**待办**才是升序 —— 老申请得先处理。
    """
    statement = (
        _read_statement()
        .where(Approval.requested_by == user_id)
        .order_by(Approval.id.desc())
    )
    return [_to_read(row) for row in session.exec(statement).all()]


def get_read(session: Session, approval_id: int) -> ApprovalRead:
    """按 id 回读一条。写接口 commit 之后用它构造返回值。"""
    row = session.exec(
        _read_statement().where(Approval.id == approval_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=_NOT_FOUND, detail="审批记录不存在")
    return _to_read(row)


def latest_for_lesson(session: Session, lesson_id: int) -> ApprovalRead | None:
    """这节课**最近一条**审批，**任何状态**（没有就是 None）。

    课程详情页把它带出去：老师据此显示「待审批 → 新时间」+ 撤回按钮，
    管理员据此看出这节课的时间为什么变过（已通过 / 已驳回 / 已撤回）。

    ⚠️ 按 **`id desc`** 取，不是 `requested_at`。id 单调递增，
       同一秒内提交的两条也能定出胜负；时间戳撞车就说不清了。
    """
    row = session.exec(
        _read_statement()
        .where(Approval.target_id == lesson_id)
        .order_by(Approval.id.desc())
        .limit(1)
    ).first()
    return _to_read(row) if row is not None else None
