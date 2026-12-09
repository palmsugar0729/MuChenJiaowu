"""老师申请排课（2026-12-09 试运行反馈 F1）。

口径：
- 老师提交 → 只写一条 `lesson_create` 的待审批申请，**不建课**
- 管理员通过 → 真正建课（费率仍从班级快照）
- 驳回 / 撤回 → 什么都不建
- 老师只能给自己排课；管理员自己排课不走审批
"""

from datetime import date as Date
from datetime import time as Time

from sqlmodel import func, select

import pytest

from app.models import (
    Approval,
    ApprovalStatus,
    Lesson,
    Role,
)


REQUEST = "/api/lessons/request"


def request_payload(**overrides) -> dict:
    payload = {
        "class_id": 1,
        "date": "2026-12-15",
        "start_time": "16:00",
        "hours": 1.5,
        "note": "临时加一节",
        "reason": "家长要求补课",
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def admin(make_user):
    return make_user("13900001001", role=Role.admin)


@pytest.fixture
def teacher(make_user):
    return make_user("13900001002", role=Role.teacher, display_name="梁筱")


@pytest.fixture
def klass(make_class):
    return make_class(name="YDY101", class_type="1对1", rate=80.0)


def request_lesson(client, actor, headers_for, klass, **overrides):
    return client.post(
        REQUEST,
        json=request_payload(class_id=klass.id, **overrides),
        headers=headers_for(actor),
    )


def lesson_count(session) -> int:
    return session.exec(select(func.count()).select_from(Lesson)).one()


def approval_count(session) -> int:
    return session.exec(select(func.count()).select_from(Approval)).one()


def pending_id(client, admin, headers_for) -> int:
    return client.get("/api/approvals", headers=headers_for(admin)).json()[0]["id"]


# ── 提交申请 ──────────────────────────────────────


def test_老师提交排课申请只写审批不建课(
    client, teacher, headers_for, klass, session
):
    """★ 核心口径：提申请的那一刻课表里什么都没有。"""
    resp = request_lesson(client, teacher, headers_for, klass)
    assert resp.status_code == 201

    body = resp.json()
    assert body["type"] == "lesson_create"
    assert body["target_id"] == 0  # 哨兵：还没有课
    assert body["status"] == "pending"
    assert body["class_id"] == klass.id
    assert body["class_name"] == "YDY101"
    assert body["class_type"] == "1对1"
    assert body["teacher_id"] == teacher.id
    assert body["teacher_name"] == "梁筱"
    assert body["new_date"] == "2026-12-15"
    assert body["new_start_time"] == "16:00:00"
    assert body["hours"] == 1.5
    assert body["note"] == "临时加一节"
    assert body["reason"] == "家长要求补课"
    assert body["lesson_date"] is None

    assert lesson_count(session) == 0
    assert approval_count(session) == 1


def test_老师只能给自己排课(
    client, teacher, make_user, headers_for, klass, session
):
    """请求体里塞别人的 teacher_id 也没用 —— schema 根本不收这个字段。"""
    other = make_user("13900001003", role=Role.teacher)

    resp = client.post(
        REQUEST,
        json={**request_payload(class_id=klass.id), "teacher_id": other.id},
        headers=headers_for(teacher),
    )
    assert resp.status_code == 201
    assert resp.json()["teacher_id"] == teacher.id

    session.expire_all()
    row = session.exec(select(Approval)).one()
    assert row.requested_by == teacher.id


def test_排课理由必填(client, teacher, headers_for, klass):
    resp = request_lesson(client, teacher, headers_for, klass, reason="   ")
    assert resp.status_code == 400
    assert "理由" in resp.json()["detail"]


def test_排课理由缺失报422(client, teacher, headers_for, klass):
    payload = request_payload(class_id=klass.id)
    payload.pop("reason")

    resp = client.post(REQUEST, json=payload, headers=headers_for(teacher))
    assert resp.status_code == 422


def test_管理员不能走申请入口(client, admin, headers_for, klass):
    """管理员自己排课直接 POST /lessons，让审批人给自己发申请没有意义。"""
    assert request_lesson(client, admin, headers_for, klass).status_code == 403


def test_未登录401(client, klass):
    assert client.post(REQUEST, json=request_payload(class_id=klass.id)).status_code == 401


def test_小班不满3人不能申请(client, teacher, headers_for, make_class):
    small = make_class(name="XB101", class_type="1对3", rate=100.0)

    resp = request_lesson(client, teacher, headers_for, small)
    assert resp.status_code == 400
    assert "3 人" in resp.json()["detail"]


def test_停用的班级不能申请(client, teacher, headers_for, make_class):
    stopped = make_class(name="YDY102", class_type="1对1", is_active=False)

    resp = request_lesson(client, teacher, headers_for, stopped)
    assert resp.status_code == 400
    assert "停用" in resp.json()["detail"]


def test_同一时间不能有两条待审批申请(
    client, teacher, headers_for, klass, session
):
    """★ 双击 / 重试会造出两条一模一样的 pending；都通过就是两节重复课。"""
    assert request_lesson(client, teacher, headers_for, klass).status_code == 201

    resp = request_lesson(client, teacher, headers_for, klass)
    assert resp.status_code == 400
    assert "待审批" in resp.json()["detail"]
    assert approval_count(session) == 1


def test_换一个时间可以再提交(client, teacher, headers_for, klass):
    assert request_lesson(client, teacher, headers_for, klass).status_code == 201
    assert (
        request_lesson(
            client, teacher, headers_for, klass, start_time="18:00"
        ).status_code
        == 201
    )


def test_这个班这个时间已有课不能申请(
    client, teacher, headers_for, klass, make_lesson
):
    """同班 + 同老师 + 同一天 + 同一开始时间已经有一节课 —— 不重复申请。"""
    make_lesson(
        klass=klass,
        teacher=teacher,
        lesson_date=Date(2026, 12, 15),
        start_time=Time(16, 0),
    )

    resp = request_lesson(client, teacher, headers_for, klass)
    assert resp.status_code == 400
    assert "已经有课" in resp.json()["detail"]


# ── 管理员待办里看得到 ─────────────────────────────


def test_管理员待办里能看到排课申请(
    client, admin, teacher, headers_for, klass
):
    request_lesson(client, teacher, headers_for, klass)

    rows = client.get("/api/approvals", headers=headers_for(admin)).json()
    assert len(rows) == 1
    row = rows[0]
    assert row["type"] == "lesson_create"
    assert row["class_name"] == "YDY101"
    assert row["teacher_name"] == "梁筱"
    assert row["new_date"] == "2026-12-15"
    assert row["hours"] == 1.5
    assert row["reason"] == "家长要求补课"


# ── 通过 ──────────────────────────────────────────


def test_通过后真的建课并快照费率(
    client, admin, teacher, headers_for, klass, session
):
    request_lesson(client, teacher, headers_for, klass)
    approval_id = pending_id(client, admin, headers_for)

    resp = client.post(
        f"/api/approvals/{approval_id}/approve", headers=headers_for(admin)
    )
    assert resp.status_code == 200

    body = resp.json()
    assert body["status"] == "approved"
    assert body["reviewed_by"] == admin.id

    session.expire_all()
    lesson = session.exec(select(Lesson)).one()
    assert lesson.class_id == klass.id
    assert lesson.teacher_id == teacher.id
    assert lesson.lesson_date == Date(2026, 12, 15)
    assert lesson.start_time == Time(16, 0)
    assert lesson.hours == 1.5
    assert lesson.rate == 80.0  # ★ 班级费率快照
    assert lesson.note == "临时加一节"
    assert lesson.created_by == teacher.id  # 申请人是老师，不是审批人


def test_通过后审批状态落库(client, admin, teacher, headers_for, klass, session):
    request_lesson(client, teacher, headers_for, klass)
    approval_id = pending_id(client, admin, headers_for)
    client.post(f"/api/approvals/{approval_id}/approve", headers=headers_for(admin))

    session.expire_all()
    row = session.get(Approval, approval_id)
    assert row.status == ApprovalStatus.approved
    assert row.reviewed_by == admin.id
    assert row.reviewed_at is not None


def test_驳回不建课(client, admin, teacher, headers_for, klass, session):
    request_lesson(client, teacher, headers_for, klass)
    approval_id = pending_id(client, admin, headers_for)

    resp = client.post(
        f"/api/approvals/{approval_id}/reject",
        json={"reason": "当天教室满了"},
        headers=headers_for(admin),
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"
    assert resp.json()["reject_reason"] == "当天教室满了"

    assert lesson_count(session) == 0


def test_通过前班级被停用则400且不建课(
    client, admin, teacher, headers_for, make_class, session
):
    """★ 申请挂着的期间班级停用了 —— 不能静默建出一节违规的课。"""
    klass = make_class(name="YDY103", class_type="1对1", rate=80.0)
    request_lesson(client, teacher, headers_for, klass)
    approval_id = pending_id(client, admin, headers_for)

    klass.is_active = False
    session.add(klass)
    session.commit()

    resp = client.post(
        f"/api/approvals/{approval_id}/approve", headers=headers_for(admin)
    )
    assert resp.status_code == 400
    assert "停用" in resp.json()["detail"]
    assert lesson_count(session) == 0

    # 申请还挂着，管理员得自己去驳回
    session.expire_all()
    assert session.get(Approval, approval_id).status == ApprovalStatus.pending


def test_重复通过报409(client, admin, teacher, headers_for, klass):
    request_lesson(client, teacher, headers_for, klass)
    approval_id = pending_id(client, admin, headers_for)

    url = f"/api/approvals/{approval_id}/approve"
    assert client.post(url, headers=headers_for(admin)).status_code == 200
    assert client.post(url, headers=headers_for(admin)).status_code == 409


def test_通过前已经有人排了同样的课则400(
    client, admin, teacher, headers_for, klass, make_lesson, session
):
    """申请挂着的期间管理员手动排了同一节 —— 再通过就是重复课。"""
    request_lesson(client, teacher, headers_for, klass)
    approval_id = pending_id(client, admin, headers_for)

    make_lesson(
        klass=klass,
        teacher=teacher,
        lesson_date=Date(2026, 12, 15),
        start_time=Time(16, 0),
    )

    resp = client.post(
        f"/api/approvals/{approval_id}/approve", headers=headers_for(admin)
    )
    assert resp.status_code == 400
    assert "已经有课" in resp.json()["detail"]
    assert lesson_count(session) == 1  # 只有手动排的那一节

    session.expire_all()
    assert session.get(Approval, approval_id).status == ApprovalStatus.pending


# ── 撤回 / 我的申请 ────────────────────────────────


def test_老师可以撤回排课申请(client, teacher, headers_for, klass, session):
    created = request_lesson(client, teacher, headers_for, klass).json()
    approval_id = created["id"]

    resp = client.post(
        f"/api/approvals/{approval_id}/withdraw", headers=headers_for(teacher)
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "withdrawn"

    # 撤回后可以重新提
    assert request_lesson(client, teacher, headers_for, klass).status_code == 201


def test_我的申请里能看到排课申请(client, teacher, headers_for, klass):
    request_lesson(client, teacher, headers_for, klass)

    rows = client.get("/api/approvals/my", headers=headers_for(teacher)).json()
    assert len(rows) == 1
    assert rows[0]["type"] == "lesson_create"
    assert rows[0]["class_name"] == "YDY101"
    assert rows[0]["hours"] == 1.5
