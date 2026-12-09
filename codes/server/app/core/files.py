"""下载相关的公共小工具 —— 目前只有导出 xlsx 用。

⚠️ 中文文件名必须走 RFC 5987：
   - `filename="salary.xlsx"` 是给老客户端的 ASCII 兜底（中文会被吃掉）
   - `filename*=UTF-8''…` 才是现代浏览器实际用的那份

放在 core/ 是因为 `/attendance/export`（工资表）和 `/students/{id}/lessons/export`
（学生上课记录）两处都要用，抄两遍迟早有一处忘了改。
"""

from urllib.parse import quote

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def content_disposition(filename: str, fallback: str = "download.xlsx") -> str:
    """拼 `Content-Disposition`。

    `fallback` 必须是 ASCII —— 那一段是给不认 RFC 5987 的老客户端看的。
    """
    return (
        f'attachment; filename="{fallback}"; '
        f"filename*=UTF-8''{quote(filename, safe='')}"
    )
