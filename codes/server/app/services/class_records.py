"""班级上课记录 —— 导出用的只读查询。

★ 2026-12-23 用户定的口径：
- 导的是**某一个班**的全部历史（在班级详情页点导出）；
- **已完成 + 已取消**都导出，还没上的「已排课」不导；
- 「备注」就是上课内容（`lessons.content`），排课备注 `lessons.note` 不导。
"""

from dataclasses import dataclass
from datetime import date as Date
from datetime import time as Time

from sqlmodel import Session, select

from app.models import Lesson, LessonStatus, User


@dataclass(frozen=True)
class ClassLessonRow:
    """导出的一行 = 这个班的一节已完成 / 已取消的课。"""

    date: Date
    start_time: Time
    hours: float
    status: str  # 中文：已完成 / 已取消
    teacher_name: str
    content: str


@dataclass(frozen=True)
class ClassLessonItem:
    """排课流水预览的一行（JSON 接口用，包含所有状态）。"""

    id: int
    date: Date
    start_time: Time
    hours: float
    status: LessonStatus
    teacher_name: str
    note: str
    content: str


_STATUS_LABELS = {
    "completed": "已完成",
    "cancelled": "已取消",
}


def _status_label(value) -> str:
    key = getattr(value, "value", value)
    return _STATUS_LABELS.get(str(key), str(key))


def lesson_records(session: Session, class_id: int) -> list[ClassLessonRow]:
    """该班所有**已完成 / 已取消**的课，按日期、开始时间排序。

    ⚠️ 不过滤日期范围：用户 2026-12-23 定「不用做月份，全导出」。
    ⚠️ 还没上的 `scheduled` 不导（用户原话：「没上的导出来干啥」）。
    """
    statement = (
        select(
            Lesson.lesson_date,
            Lesson.start_time,
            Lesson.hours,
            Lesson.status,
            User.display_name,
            Lesson.content,
        )
        .join(User, User.id == Lesson.teacher_id)
        .where(
            Lesson.class_id == class_id,
            Lesson.status.in_([LessonStatus.completed, LessonStatus.cancelled]),
        )
        .order_by(Lesson.lesson_date, Lesson.start_time, Lesson.id)
    )

    return [
        ClassLessonRow(
            date=lesson_date,
            start_time=start_time,
            hours=hours,
            status=_status_label(lesson_status),
            teacher_name=teacher_name,
            content=content or "",
        )
        for (
            lesson_date, start_time, hours, lesson_status, teacher_name, content,
        ) in session.exec(statement).all()
    ]


def all_lessons(session: Session, class_id: int) -> list[ClassLessonItem]:
    """该班**所有状态**的排课流水，按日期、开始时间、id 排序。

    排课流水预览用（2026-12-25 用户加）：已排课 / 已完成 / 已取消都列，
    跟导出（只导已完成 + 已取消）不同。返回 `status` 枚举本身，前端按状态显示标签。
    """
    statement = (
        select(
            Lesson.id,
            Lesson.lesson_date,
            Lesson.start_time,
            Lesson.hours,
            Lesson.status,
            User.display_name,
            Lesson.note,
            Lesson.content,
        )
        .join(User, User.id == Lesson.teacher_id)
        .where(Lesson.class_id == class_id)
        .order_by(Lesson.lesson_date, Lesson.start_time, Lesson.id)
    )

    return [
        ClassLessonItem(
            id=lesson_id,
            date=lesson_date,
            start_time=start_time,
            hours=hours,
            status=lesson_status,
            teacher_name=teacher_name,
            note=note or "",
            content=content or "",
        )
        for (
            lesson_id, lesson_date, start_time, hours, lesson_status,
            teacher_name, note, content,
        ) in session.exec(statement).all()
    ]
