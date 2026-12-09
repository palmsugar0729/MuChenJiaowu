"""学生上课记录 —— 导出成一张简单的 xlsx。

与 `salary_excel.py` 的关系：
- 样式（表头底色、细边框、居中）保持一致，看起来是同一个系统出的表；
- 但**不追求与桌面版逐单元格一致** —— 这是新表，没有历史版本要对拍。
- `WEEKDAY_NAMES` / `safe_filename` 直接复用工资表那份，避免两个文件各写一套、
  改一个忘一个。

表结构（9 列）：
    日期 / 星期 / 开始时间 / 课时 / 班级 / 班型 / 任课老师 / 出勤 / 上课内容

⚠️ 本模块只依赖标准库 + openpyxl，不 import app.models / app.db ——
   数据由调用方整理成 `services.student_records.StudentLessonRow` 传进来，
   可以脱离数据库直接单测。
"""

from io import BytesIO
from typing import TYPE_CHECKING

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from app.exporters.salary_excel import (
    HEADER_FILL,
    THIN_BORDER,
    WEEKDAY_NAMES,
    safe_filename,
)

if TYPE_CHECKING:
    # 只用于类型标注；运行时不 import service（导出器保持 stdlib + openpyxl）。
    # 实际调用方传的是 `services.student_records.StudentLessonRow`，鸭子类型。
    from app.services.student_records import StudentLessonRow

SHEET_TITLE = "上课记录"

HEADERS = [
    "日期", "星期", "开始时间", "课时", "班级", "班型", "任课老师", "出勤", "上课内容",
]

COLUMN_WIDTHS = [13, 8, 10, 10, 18, 10, 12, 10, 45]

TITLE_FONT = Font(bold=True, size=16)
HEADER_FONT = Font(bold=True, size=11)
NORMAL_FONT = Font(size=11)
BOLD_FONT = Font(bold=True, size=11)

CENTER = Alignment(horizontal="center", vertical="center")
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)


def render_sheet(
    ws, *, student_name: str, level: str | None, rows: list["StudentLessonRow"]
) -> None:
    rows = sorted(rows, key=lambda r: (r.date, r.start_time))

    # 第 1 行：标题
    ws.merge_cells("A1:I1")
    ws["A1"] = SHEET_TITLE
    ws["A1"].font = TITLE_FONT
    ws["A1"].alignment = CENTER

    # 第 2 行：学生信息
    ws["A2"] = "学生："
    ws["A2"].font = NORMAL_FONT
    ws["B2"] = student_name
    ws["B2"].font = NORMAL_FONT
    ws["D2"] = "级别："
    ws["D2"].font = NORMAL_FONT
    ws["E2"] = level or "—"
    ws["E2"].font = NORMAL_FONT

    # 第 3 行：表头
    for col_idx, header in enumerate(HEADERS, start=1):
        cell = ws.cell(row=3, column=col_idx, value=header)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = CENTER
        cell.border = THIN_BORDER

    # 数据行
    row_num = 4
    for rec in rows:
        _write_row(ws, row_num, rec)
        row_num += 1

    # 合计行：课时合计。没有记录时整行不写（同工资表）。
    if rows:
        last_data_row = row_num - 1
        total_row = row_num

        label = ws.cell(row=total_row, column=3, value="合计")
        label.font = BOLD_FONT
        label.alignment = CENTER
        label.border = THIN_BORDER

        total = ws.cell(row=total_row, column=4)
        total.value = f"=SUM(D4:D{last_data_row})"
        total.number_format = "0.00"
        total.font = BOLD_FONT
        total.alignment = CENTER
        total.border = THIN_BORDER

        # 其余格子补边框，表看起来是完整的一行
        for col_idx in range(1, len(HEADERS) + 1):
            cell = ws.cell(row=total_row, column=col_idx)
            if cell.value is None:
                cell.border = THIN_BORDER

    # 列宽 + 冻结表头
    for col_idx, width in enumerate(COLUMN_WIDTHS, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width
    ws.freeze_panes = "A4"


def _write_row(ws, row: int, rec: "StudentLessonRow") -> None:
    values = [
        rec.date,
        WEEKDAY_NAMES[rec.date.weekday()],
        rec.start_time.strftime("%H:%M"),
        rec.hours,
        rec.class_name,
        rec.class_type,
        rec.teacher_name,
        rec.attendance,
        rec.content,
    ]
    for col_idx, val in enumerate(values, start=1):
        cell = ws.cell(row=row, column=col_idx)
        cell.value = val
        cell.font = NORMAL_FONT
        cell.alignment = CENTER if col_idx <= 8 else LEFT
        cell.border = THIN_BORDER
        if col_idx == 4:
            cell.number_format = "0.00"


def build_bytes(
    *, student_name: str, level: str | None, rows: list["StudentLessonRow"]
) -> bytes:
    if not rows:
        raise ValueError("没有上课记录可导出")

    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_TITLE
    render_sheet(ws, student_name=student_name, level=level, rows=rows)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
