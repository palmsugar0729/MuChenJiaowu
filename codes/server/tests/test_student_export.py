"""学生上课记录导出（2026-12-09 试运行反馈 F2）。

口径：
- 只导**已完成**的课；已取消、还没上的课不算
- 请假 / 缺勤也列出来并标明状态（那也是真实考勤记录）
- 学生停用了照样能导
"""

from datetime import date as Date
from datetime import datetime as DateTime
from datetime import time as Time
from io import BytesIO
from urllib.parse import quote

from openpyxl import load_workbook

from app.exporters.salary_excel import WEEKDAY_NAMES
from app.models import Attendance, AttendanceStatus, LessonStatus, Role
from app.routers.attendance import XLSX_MEDIA_TYPE

EXPORT = "/api/students/{student_id}/lessons/export"


def export(client, student, headers) -> object:
    return client.get(EXPORT.format(student_id=student.id), headers=headers)


def load(content: bytes):
    return load_workbook(BytesIO(content))


def add_attendance(session, lesson, student, status):
    session.add(
        Attendance(lesson_id=lesson.id, student_id=student.id, status=status)
    )
    session.commit()


def test_导出响应是xlsx且文件名带中文(
    client, make_class, make_student, make_lesson, make_user, headers_for, session
):
    klass = make_class(name="STU001", class_type="1对1", rate=80.0)
    teacher = make_user("13900002001", role=Role.teacher, display_name="梁筱")
    student = make_student(name="张三")
    lesson = make_lesson(
        klass=klass,
        teacher=teacher,
        lesson_date=Date(2026, 12, 1),
        start_time=Time(9, 0),
        hours=1.5,
        content="U5 单词",
        status=LessonStatus.completed,
    )
    add_attendance(session, lesson, student, AttendanceStatus.present)

    resp = export(client, student, headers_for(teacher))
    assert resp.status_code == 200
    assert resp.headers["content-type"] == XLSX_MEDIA_TYPE

    disposition = resp.headers["content-disposition"]
    assert "filename*=UTF-8''" in disposition
    assert quote("张三_上课记录.xlsx", safe="") in disposition


def test_表头学生信息与数据行(
    client, make_class, make_student, make_lesson, make_user, headers_for, session
):
    klass = make_class(name="STU002", class_type="1对2", rate=100.0)
    teacher = make_user("13900002002", role=Role.teacher, display_name="王五")
    student = make_student(name="李四", level="N2")
    lesson = make_lesson(
        klass=klass,
        teacher=teacher,
        lesson_date=Date(2026, 12, 1),
        start_time=Time(9, 15),
        hours=1.5,
        content="课文第一段",
        status=LessonStatus.completed,
    )
    add_attendance(session, lesson, student, AttendanceStatus.present)

    ws = load(export(client, student, headers_for(teacher)).content).active

    assert ws.title == "上课记录"
    assert [str(r) for r in ws.merged_cells.ranges] == ["A1:I1"]
    assert ws["A1"].value == "上课记录"
    assert ws["A2"].value == "学生："
    assert ws["B2"].value == "李四"
    assert ws["D2"].value == "级别："
    assert ws["E2"].value == "N2"

    headers = [ws.cell(row=3, column=i).value for i in range(1, 10)]
    assert headers == [
        "日期", "星期", "开始时间", "课时", "班级", "班型",
        "任课老师", "出勤", "上课内容",
    ]

    assert ws["A4"].value == DateTime(2026, 12, 1)
    assert ws["B4"].value == WEEKDAY_NAMES[Date(2026, 12, 1).weekday()]
    assert ws["C4"].value == "09:15"
    assert ws["D4"].value == 1.5
    assert ws["E4"].value == "STU002"
    assert ws["F4"].value == "1对2"
    assert ws["G4"].value == "王五"
    assert ws["H4"].value == "出勤"
    assert ws["I4"].value == "课文第一段"


def test_请假缺勤也列出来并标状态(
    client, make_class, make_student, make_lesson, make_user, headers_for, session
):
    klass = make_class(name="STU003", class_type="1对3", rate=100.0)
    teacher = make_user("13900002003", role=Role.teacher, display_name="赵六")
    student = make_student(name="王小明")

    cases = [
        (Date(2026, 12, 2), AttendanceStatus.leave),
        (Date(2026, 12, 3), AttendanceStatus.absent),
    ]
    for day, attendance_status in cases:
        lesson = make_lesson(
            klass=klass,
            teacher=teacher,
            lesson_date=day,
            status=LessonStatus.completed,
            content="测试",
        )
        add_attendance(session, lesson, student, attendance_status)

    ws = load(export(client, student, headers_for(teacher)).content).active
    assert [ws[f"H{row}"].value for row in (4, 5)] == ["请假", "缺勤"]


def test_已取消和还没上的课不算(
    client, make_class, make_student, make_lesson, make_user, headers_for, session
):
    klass = make_class(name="STU004", class_type="1对1", rate=80.0)
    teacher = make_user("13900002004", role=Role.teacher)
    student = make_student(name="陈七")

    done = make_lesson(
        klass=klass,
        teacher=teacher,
        lesson_date=Date(2026, 12, 1),
        status=LessonStatus.completed,
        content="已上",
    )
    cancelled = make_lesson(
        klass=klass,
        teacher=teacher,
        lesson_date=Date(2026, 12, 2),
        status=LessonStatus.cancelled,
        content="取消",
    )
    scheduled = make_lesson(
        klass=klass,
        teacher=teacher,
        lesson_date=Date(2026, 12, 3),
        status=LessonStatus.scheduled,
    )
    for lesson in (done, cancelled, scheduled):
        add_attendance(session, lesson, student, AttendanceStatus.present)

    ws = load(export(client, student, headers_for(teacher)).content).active
    # 只有 1 行数据：第 4 行是它，第 5 行是合计
    assert ws["A4"].value == DateTime(2026, 12, 1)
    assert ws["C5"].value == "合计"
    assert ws["D5"].value == "=SUM(D4:D4)"
    assert ws.max_row == 5


def test_合计行是公式(
    client, make_class, make_student, make_lesson, make_user, headers_for, session
):
    klass = make_class(name="STU005", class_type="1对1", rate=80.0)
    teacher = make_user("13900002005", role=Role.teacher)
    student = make_student(name="周八")

    for day, hours in ((Date(2026, 12, 1), 1.5), (Date(2026, 12, 2), 2.0)):
        lesson = make_lesson(
            klass=klass,
            teacher=teacher,
            lesson_date=day,
            hours=hours,
            status=LessonStatus.completed,
            content="测试",
        )
        add_attendance(session, lesson, student, AttendanceStatus.present)

    ws = load(export(client, student, headers_for(teacher)).content).active

    assert ws["C6"].value == "合计"
    assert ws["D6"].value == "=SUM(D4:D5)"
    assert ws["D6"].font.bold


def test_停用的学生也能导(
    client, make_class, make_student, make_lesson, make_user, headers_for, session
):
    """历史记录是欠着的，跟工资表里「停用的老师仍能导」同理。"""
    klass = make_class(name="STU006", class_type="1对1", rate=80.0)
    teacher = make_user("13900002006", role=Role.teacher)
    student = make_student(name="停用的学生", is_active=False)

    lesson = make_lesson(
        klass=klass,
        teacher=teacher,
        lesson_date=Date(2026, 12, 1),
        status=LessonStatus.completed,
        content="上过",
    )
    add_attendance(session, lesson, student, AttendanceStatus.present)

    assert export(client, student, headers_for(teacher)).status_code == 200


def test_没有记录返回400(client, make_student, teacher_headers):
    student = make_student(name="没上过课")
    resp = export(client, student, teacher_headers)

    assert resp.status_code == 400
    assert "没有已完成" in resp.json()["detail"]


def test_学生不存在404(client, teacher_headers):
    resp = client.get(EXPORT.format(student_id=999999), headers=teacher_headers)
    assert resp.status_code == 404


def test_未登录401(client, make_student):
    student = make_student(name="未登录")
    assert client.get(EXPORT.format(student_id=student.id)).status_code == 401
