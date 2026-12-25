"""班级排课流水预览接口（2026-12-25 加）。

跟导出不同：这里返回该班**所有状态**的课（已排课 / 已完成 / 已取消），
供班级详情页「详情预览」跳转查看。
"""

from datetime import date as Date
from datetime import time as Time

from app.models import LessonStatus, Role

URL = "/api/classes/{class_id}/lessons"


def test_返回所有状态的课并按日期排序(
    client, make_class, make_user, make_lesson, headers_for
):
    klass = make_class(name="YDY301")
    teacher = make_user("13900004001", role=Role.teacher, display_name="梁筱")
    make_lesson(
        klass=klass, teacher=teacher, lesson_date=Date(2026, 12, 3),
        start_time=Time(9, 0), status=LessonStatus.scheduled, note="待上",
    )
    make_lesson(
        klass=klass, teacher=teacher, lesson_date=Date(2026, 12, 1),
        start_time=Time(18, 0), status=LessonStatus.completed, content="上完了",
    )
    make_lesson(
        klass=klass, teacher=teacher, lesson_date=Date(2026, 12, 2),
        start_time=Time(10, 0), status=LessonStatus.cancelled,
    )

    resp = client.get(URL.format(class_id=klass.id), headers=headers_for(teacher))
    assert resp.status_code == 200
    body = resp.json()
    assert [row["lesson_date"] for row in body] == [
        "2026-12-01", "2026-12-02", "2026-12-03",
    ]
    assert [row["status"] for row in body] == [
        "completed", "cancelled", "scheduled",
    ]
    assert body[0]["teacher_name"] == "梁筱"
    assert body[0]["content"] == "上完了"
    assert body[2]["note"] == "待上"


def test_老师能看到这个班其他老师的课(
    client, make_class, make_user, make_lesson, headers_for
):
    """班级详情 / 导出本来就是班级维度；排课流水也一样，不是只看自己的课。"""
    klass = make_class(name="YDY302")
    me = make_user("13900004002", role=Role.teacher, display_name="我")
    other = make_user("13900004003", role=Role.teacher, display_name="别人")
    make_lesson(klass=klass, teacher=me, status=LessonStatus.completed)
    make_lesson(klass=klass, teacher=other, status=LessonStatus.completed)

    body = client.get(URL.format(class_id=klass.id), headers=headers_for(me)).json()
    assert {row["teacher_name"] for row in body} == {"我", "别人"}


def test_未登录401(client, make_class):
    klass = make_class(name="YDY303")
    assert client.get(URL.format(class_id=klass.id)).status_code == 401


def test_班级不存在404(client, teacher_headers):
    assert client.get(URL.format(class_id=999999), headers=teacher_headers).status_code == 404
