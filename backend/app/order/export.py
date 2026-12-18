"""單據匯出 Excel:欄位依角色決定(業務沒有成本與毛利),與畫面上看到的一致。"""
from io import BytesIO
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from ..common.config import settings
from ..common.deps import can_see_cost
from ..user.model import User
from .model import Order

MONEY, PRICE, PCT = "#,##0", "#,##0.00", "0.0%"
HEAD_FONT, HEAD_FILL = Font(bold=True), PatternFill("solid", fgColor="E8EEF5")


def _sheet(ws, head: list[tuple[str, str | None, int]], rows: list[list]) -> None:
    """head:(標題, 數字格式, 欄寬)。"""
    ws.append([h for h, _, _ in head])
    for c in ws[1]:
        c.font, c.fill = HEAD_FONT, HEAD_FILL
    for r in rows:
        ws.append(r)
    for i, (_, fmt, width) in enumerate(head, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
        if fmt:
            for (cell,) in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                cell.number_format = fmt
    ws.freeze_panes = "A2"


def orders_xlsx(orders: list[Order], user: User) -> bytes:
    cost = can_see_cost(user)
    tz = ZoneInfo(settings.timezone)
    wb = Workbook()

    head = [("單號", None, 18), ("客戶", None, 24), ("業務", None, 10), ("狀態", None, 8), ("建立日期", None, 12),
            ("價格日期", None, 12), ("合計", MONEY, 14)]
    if cost:
        head += [("總成本", MONEY, 14), ("毛利率", PCT, 9)]
    rows = []
    for o in orders:
        row = [o.order_no, o.customer.name, o.sales.name, o.status, o.created_at.astimezone(tz).date().isoformat(),
               o.price_date.isoformat(), float(o.total_amount)]
        if cost:
            total_cost = sum(float(i.total_cost) * i.qty for i in o.items)
            row += [total_cost, (float(o.total_amount) - total_cost) / float(o.total_amount) if o.total_amount else 0]
        rows.append(row)
    ws = wb.active
    ws.title = "單據"
    _sheet(ws, head, rows)

    head = [("單號", None, 18), ("客戶", None, 24), ("商品", None, 18), ("數量", MONEY, 10), ("單價", PRICE, 12),
            ("量大折扣", PCT, 9), ("小計", MONEY, 14)]
    if cost:
        head += [("成本/件", PRICE, 12), ("毛利率", PCT, 9)]
    rows = []
    for o in orders:
        for i in o.items:
            row = [o.order_no, o.customer.name, i.product.name, i.qty, float(i.final_unit_price),
                   float(i.volume_discount), float(i.line_total)]
            if cost:
                row += [float(i.total_cost), float(i.final_margin)]
            rows.append(row)
    _sheet(wb.create_sheet("明細"), head, rows)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
