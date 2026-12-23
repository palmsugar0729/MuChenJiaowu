"""班级上课记录 —— 导出成一张简单的 xlsx。

★ 2026-12-23 用户定的样式：
- 白底、细边框、表头加粗，**都不加底色**（不沿用工资表按班级配色的那套）；
- 顶部：标题、班级名、任课老师（任课老师放在顶部，不单独占一列）；
- 列：日期 / 时间段 / 课时 / 状态 / 备注（备注 = 上课内容）；
- 最后一行：当前剩余课时（在册学生合计，不展开明细）。

⚠️ 本模块只依赖标准库 + openpyxl，不 import app.models / app.db ——
   数据由调用方整理成 `services.class_records.ClassLessonRow` 传进来。
"""

from datetime import time as Time
from io import BytesIO
from typing import TYPE_CHECKING

from openpyxl import Workbook
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

from app.exporters.salary_excel import (
    BOLD_FONT,
    CENTER,
    HEADER_FONT,
    NORMAL_FONT,
    THIN_BORDER,
    TITLE_FONT,
    safe_filename,
)

if TYPE_CHECKING:
    from app.services.class_records import ClassLessonRow

SHEET_TITLE = "上课记录"
TITLE = "班级上课记录"

HEADERS = ["日期", "时间段", "课时", "状态", "备注"]
COLUMN_WIDTHS = [13, 16, 10, 10, 45]

WRAP_LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)


def time_range(start_time: Time, hours: float) -> str:
    """`09:00` + 1.5 课时 → `09:00–10:30`。

    ⚠️ 跟前端课程详情 / 时间轴同一套算法：`round(hours * 60)` 分钟。
    `1.83 课时 × 60 = 109.8 → 110 分钟 → 10:50`。
    """
    total = start_time.hour * 60 + start_time.minute + round(hours * 60)
    end = f"{(total // 60) % 24:02d}:{total % 60:02d}"
    return f"{start_time.strftime('%H:%M')}–{end}"


def render_sheet(
    ws,
    *,
    class_name: str,
    teacher_names: list[str],
    rows: list["ClassLessonRow"],
    remaining_hours: float,
) -> None:
    rows = sorted(rows, key=lambda r: (r.date, r.start_time))

    # 第 1 行：标题
    ws.merge_cells("A1:E1")
    ws["A1"] = TITLE
    ws["A1"].font = TITLE_FONT
    ws["A1"].alignment = CENTER

    # 第 2 行：班级 + 任课老师（老师放顶部，不占列）
    ws["A2"] = "班级："
    ws["A2"].font = NORMAL_FONT
    ws["B2"] = class_name
    ws["B2"].font = NORMAL_FONT
    ws["D2"] = "任课老师："
    ws["D2"].font = NORMAL_FONT
    ws["E2"] = "、".join(teacher_names) if teacher_names else "—"
    ws["E2"].font = NORMAL_FONT

    # 第 3 行：表头（加粗 + 细边框，不加底色）
    for col_idx, header in enumerate(HEADERS, start=1):
        cell = ws.cell(row=3, column=col_idx, value=header)
        cell.font = HEADER_FONT
        cell.alignment = CENTER
        cell.border = THIN_BORDER

    # 数据行
    row_num = 4
    for rec in rows:
        _write_row(ws, row_num, rec)
        row_num += 1

    # 最后一行：当前剩余课时（在册学生合计），空一行再写
    footer_row = row_num + 1
    label = ws.cell(row=footer_row, column=1, value="当前剩余课时")
    label.font = BOLD_FONT
    label.alignment = CENTER

    total = ws.cell(row=footer_row, column=2, value=round(remaining_hours, 2))
    total.number_format = "0.00"
    total.font = BOLD_FONT
    total.alignment = CENTER

    note = ws.cell(row=footer_row, column=3, value="（在册学生合计）")
    note.font = NORMAL_FONT
    note.alignment = CENTER

    # 列宽 + 冻结表头
    for col_idx, width in enumerate(COLUMN_WIDTHS, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width
    ws.freeze_panes = "A4"


def _write_row(ws, row: int, rec: "ClassLessonRow") -> None:
    values = [
        rec.date,
        time_range(rec.start_time, rec.hours),
        rec.hours,
        rec.status,
        rec.content,
    ]
    for col_idx, val in enumerate(values, start=1):
        cell = ws.cell(row=row, column=col_idx)
        cell.value = val
        cell.font = NORMAL_FONT
        cell.alignment = WRAP_LEFT if col_idx == 5 else CENTER
        cell.border = THIN_BORDER
        if col_idx == 3:
            cell.number_format = "0.00"


def build_bytes(
    *,
    class_name: str,
    teacher_names: list[str],
    rows: list["ClassLessonRow"],
    remaining_hours: float,
) -> bytes:
    if not rows:
        raise ValueError("没有上课记录可导出")

    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_TITLE
    render_sheet(
        ws,
        class_name=class_name,
        teacher_names=teacher_names,
        rows=rows,
        remaining_hours=remaining_hours,
    )

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
