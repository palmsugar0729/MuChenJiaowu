"""班级上课记录导出（2026-12-23 用户定）。

口径：
- 在班级详情页导出这个班的全部记录（不按月份）；
- 只导**已完成 + 已取消**，还没上的「已排课」不导；
- 白底不配色；顶部有班级名 / 任课老师；备注列 = 上课内容；
- 最后一行是「当前剩余课时」= 当前在册学生余额合计。
"""

from datetime import date as Date
from datetime import time as Time
from io import BytesIO
from urllib.parse import quote

from openpyxl import load_workbook

from app.models import LessonStatus, Role
from app.routers.attendance import XLSX_MEDIA_TYPE

EXPORT = "/api/classes/{class_id}/lessons/export"


def export(client, klass, headers):
    return client.get(EXPORT.format(class_id=klass.id), headers=headers)


def load(content: bytes):
    return load_workbook(BytesIO(content))


def test_导出响应是xlsx且文件名带中文(
    client, make_class, make_user, make_student, make_lesson, enroll, headers_for
):
    klass = make_class(name="YDY201", class_type="1对1", rate=80.0)
    teacher = make_user("13900003001", role=Role.teacher, display_name="梁筱")
    student = make_student(name="张三")
    enroll(klass, student)
    make_lesson(
        klass=klass,
        teacher=teacher,
        lesson_date=Date(2026, 12, 1),
        status=LessonStatus.completed,
        content="U5 单词",
    )

    resp = export(client, klass, headers_for(teacher))
    assert resp.status_code == 200
    assert resp.headers["content-type"] == XLSX_MEDIA_TYPE
    disposition = resp.headers["content-disposition"]
    assert "filename*=UTF-8''" in disposition
    assert quote("YDY201_上课记录.xlsx", safe="") in disposition


def test_表头班级老师与数据行(
    client, make_class, make_user, make_student, make_lesson, enroll, fund, headers_for
):
    klass = make_class(name="YDY202", class_type="1对1", rate=80.0)
    teacher = make_user("13900003002", role=Role.teacher, display_name="梁筱")
    student = make_student(name="张三")
    fund(student, 10.0)
    enroll(klass, student)

    make_lesson(
        klass=klass,
        teacher=teacher,
        lesson_date=Date(2026, 12, 1),
        start_time=Time(9, 0),
        hours=1.5,
        status=LessonStatus.completed,
        content="U5 单词",
    )
    make_lesson(
        klass=klass,
        teacher=teacher,
        lesson_date=Date(2026, 12, 2),
        start_time=Time(18, 0),
        hours=1.0,
        status=LessonStatus.cancelled,
        content="临时停课",
    )
    make_lesson(
        klass=klass,
        teacher=teacher,
        lesson_date=Date(2026, 12, 3),
        start_time=Time(9, 0),
        hours=2.0,
        status=LessonStatus.scheduled,
    )

    ws = load(export(client, klass, headers_for(teacher)).content).active

    assert ws.title == "上课记录"
    assert [str(r) for r in ws.merged_cells.ranges] == ["A1:E1"]
    assert ws["A1"].value == "班级上课记录"
    assert ws["A2"].value == "班级："
    assert ws["B2"].value == "YDY202"
    assert ws["D2"].value == "任课老师："
    assert ws["E2"].value == "梁筱"

    headers = [ws.cell(row=3, column=i).value for i in range(1, 6)]
    assert headers == ["日期", "时间段", "课时", "状态", "备注"]

    assert ws["A4"].value.date() == Date(2026, 12, 1)
    assert ws["B4"].value == "09:00–10:30"
    assert ws["C4"].value == 1.5
    assert ws["D4"].value == "已完成"
    assert ws["E4"].value == "U5 单词"

    assert ws["A5"].value.date() == Date(2026, 12, 2)
    assert ws["B5"].value == "18:00–19:00"
    assert ws["D5"].value == "已取消"
    assert ws["E5"].value == "临时停课"

    # 已排课没导出来：只有 2 行数据 + 空行 + 页脚
    assert ws.max_row == 7
    assert ws["A7"].value == "当前剩余课时"
    assert ws["B7"].value == 10.0
    assert ws["C7"].value == "（在册学生合计）"


def test_白底不配色(
    client, make_class, make_user, make_student, make_lesson, enroll, headers_for
):
    klass = make_class(name="YDY203")
    teacher = make_user("13900003003", role=Role.teacher)
    student = make_student(name="李四")
    enroll(klass, student)
    make_lesson(
        klass=klass,
        teacher=teacher,
        lesson_date=Date(2026, 12, 1),
        status=LessonStatus.completed,
        content="测试",
    )

    ws = load(export(client, klass, headers_for(teacher)).content).active

    assert ws["A3"].fill.fill_type is None
    assert ws["A4"].fill.fill_type is None
    assert ws["E4"].fill.fill_type is None


def test_任课老师多个时都列在顶部(
    client, make_class, make_user, make_student, make_lesson, enroll, headers_for
):
    klass = make_class(name="YDY204")
    first = make_user("13900003004", role=Role.teacher, display_name="梁筱")
    second = make_user("13900003005", role=Role.teacher, display_name="王五")
    student = make_student(name="张三")
    enroll(klass, student)

    make_lesson(
        klass=klass, teacher=first, lesson_date=Date(2026, 11, 1),
        status=LessonStatus.completed, content="第一节",
    )
    make_lesson(
        klass=klass, teacher=second, lesson_date=Date(2026, 11, 2),
        status=LessonStatus.completed, content="第二节",
    )

    ws = load(export(client, klass, headers_for(first)).content).active
    assert ws["E2"].value == "梁筱、王五"


def test_剩余课时只算当前在册学生(
    client, make_class, make_user, make_student, make_lesson, enroll, fund, headers_for
):
    klass = make_class(name="YDY205")
    teacher = make_user("13900003006", role=Role.teacher)
    staying = make_student(name="在册的")
    left = make_student(name="退班的")
    fund(staying, 10.0)
    fund(left, 5.0)
    enroll(klass, staying, joined_on=Date(2026, 9, 1))
    enroll(klass, left, joined_on=Date(2026, 9, 1), left_on=Date(2026, 10, 1))
    make_lesson(
        klass=klass, teacher=teacher, lesson_date=Date(2026, 11, 1),
        status=LessonStatus.completed, content="测试",
    )

    ws = load(export(client, klass, headers_for(teacher)).content).active
    assert ws["B6"].value == 10.0


def test_1小时50分的时间段(
    client, make_class, make_user, make_student, make_lesson, enroll, headers_for
):
    klass = make_class(name="YDY206")
    teacher = make_user("13900003007", role=Role.teacher)
    student = make_student(name="张三")
    enroll(klass, student)
    make_lesson(
        klass=klass,
        teacher=teacher,
        lesson_date=Date(2026, 12, 1),
        start_time=Time(9, 0),
        hours=1.83,
        status=LessonStatus.completed,
        content="测试",
    )

    ws = load(export(client, klass, headers_for(teacher)).content).active
    assert ws["B4"].value == "09:00–10:50"


def test_没有可导出记录返回400(
    client, make_class, make_user, make_lesson, headers_for
):
    klass = make_class(name="YDY207")
    teacher = make_user("13900003008", role=Role.teacher)
    make_lesson(
        klass=klass, teacher=teacher, status=LessonStatus.scheduled
    )

    resp = export(client, klass, headers_for(teacher))
    assert resp.status_code == 400
    assert "没有可导出" in resp.json()["detail"]


def test_未登录401(client, make_class):
    klass = make_class(name="YDY208")
    assert client.get(EXPORT.format(class_id=klass.id)).status_code == 401


def test_班级不存在404(client, teacher_headers):
    assert client.get(EXPORT.format(class_id=999999), headers=teacher_headers).status_code == 404
