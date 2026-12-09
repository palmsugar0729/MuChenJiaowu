"""学生上课记录 —— 导出用的只读查询。

★ 口径：**只算 `status='completed'` 的课**。已取消（课时已退）、还没上的课都不算。
  请假 / 缺勤的课**照样列出来**并标明状态 —— 那也是一条真实的考勤记录，
  导出时不该悄悄消失。

⚠️ 这里不 commit（只读，本来也不需要）。
"""

from dataclasses import dataclass
from datetime import date as Date
from datetime import time as Time

from sqlmodel import Session, select

from app.models import Attendance, Class, Lesson, LessonStatus, User


@dataclass(frozen=True)
class StudentLessonRow:
    """一节已完成的课 + 这名学生的出勤状态。纯数据，不挂 ORM 对象出去。"""

    date: Date
    start_time: Time
    hours: float
    class_name: str
    class_type: str
    teacher_name: str
    attendance: str  # 中文：出勤 / 请假 / 缺勤
    content: str


# 枚举落库是成员名，读回来可能是枚举对象也可能是字符串，两种都兜住。
_ATTENDANCE_LABELS = {
    "present": "出勤",
    "leave": "请假",
    "absent": "缺勤",
}


def _attendance_label(value) -> str:
    key = getattr(value, "value", value)
    return _ATTENDANCE_LABELS.get(str(key), str(key))


def lesson_records(session: Session, student_id: int) -> list[StudentLessonRow]:
    """某个学生所有**已完成**课程的出勤记录，按日期、时间排序。

    ⚠️ 从 `attendance` 出发而不是从 `hour_transactions` 出发：
       consume 流水只能说明「扣了课时」，说明不了「人来没来」——
       小班全员扣课时，请假的人也有 consume。要证明到课，考勤才是源头。
    """
    statement = (
        select(
            Lesson.lesson_date,
            Lesson.start_time,
            Lesson.hours,
            Class.name,
            Class.class_type,
            User.display_name,
            Attendance.status,
            Lesson.content,
        )
        .join(Attendance, Attendance.lesson_id == Lesson.id)
        .join(Class, Class.id == Lesson.class_id)
        .join(User, User.id == Lesson.teacher_id)
        .where(
            Attendance.student_id == student_id,
            Lesson.status == LessonStatus.completed,
        )
        .order_by(Lesson.lesson_date, Lesson.start_time, Lesson.id)
    )

    return [
        StudentLessonRow(
            date=lesson_date,
            start_time=start_time,
            hours=hours,
            class_name=class_name,
            class_type=class_type,
            teacher_name=teacher_name,
            attendance=_attendance_label(attendance_status),
            content=content,
        )
        for (
            lesson_date, start_time, hours, class_name, class_type,
            teacher_name, attendance_status, content,
        ) in session.exec(statement).all()
    ]
