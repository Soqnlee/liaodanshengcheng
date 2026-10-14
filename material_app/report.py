from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import csv
import io
import os
import re
import sys
import tempfile

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from .model import Part, fmt, group_lines, materials, orders, rooms, process_totals, process_totals_by_material


FONT = "MaterialChinese"
PAGE_W, PAGE_H = A4
LEFT, RIGHT = 22, PAGE_W - 22
TABLE_W = RIGHT - LEFT
NAME_W, QTY_W = TABLE_W - 134, 42
ROW_MIN, FONT_SIZE = 20, 9
TOP, BOTTOM = PAGE_H - 78, 53
HEADER_COLOR = (.20, .22, .24)


def register_font():
    if FONT in pdfmetrics.getRegisteredFontNames():
        return
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    candidates = [base / "assets" / "NotoSansSC-Regular.ttf", Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/simsun.ttc"]
    for p in candidates:
        if p.exists():
            pdfmetrics.registerFont(TTFont(FONT, str(p), subfontIndex=0))
            return
    raise RuntimeError("缺少中文字体，请保留软件自带的 assets 字体文件")


@dataclass(frozen=True)
class ReportOptions:
    title: str = "产品物料单"
    merge: bool = True
    cabinet: bool = False
    mode: str = "finished"
    simple: bool = False
    summary_9mm: bool = True


@dataclass
class ReportRow:
    names: list[str]
    height: float
    quantity: str = ""
    size: str = ""
    material: bool = False
    room_header: bool = False
    spacer: bool = False
    section_header: bool = False


@dataclass
class Page:
    address: str
    room: str
    customers: str
    rows: list[ReportRow] = field(default_factory=list)
    room_page: int = 0
    room_pages: int = 0


def wrap(text: str, width: float, size: float = FONT_SIZE) -> list[str]:
    lines, current = [], ""
    for ch in text.replace("\r", "").replace("\t", " "):
        if ch == "\n":
            lines.append(current)
            current = ""
        elif current and pdfmetrics.stringWidth(current + ch, FONT, size) > width:
            lines.append(current)
            current = ch
        else:
            current += ch
    if current or not lines:
        lines.append(current)
    return lines


def row(text, quantity="", size="", material=False):
    names = wrap(text, TABLE_W - 12 if material else NAME_W - 12)
    return ReportRow(names, max(ROW_MIN, len(names) * 13 + 8), str(quantity), str(size), material)


def material_heading(material_parts):
    material, color, thickness = material_parts[0].material_key
    count = sum(p.quantity for p in material_parts)
    area = sum((p.area for p in material_parts), Decimal(0))
    return f"材料：{material} · {color} / {fmt(thickness)}mm / {count}块 / {area:.3f}㎡"


def paginate_simple(parts: list[Part]) -> list[Page]:
    """简版按地址排版，房间连续排列，最后附该地址的数量汇总。"""
    register_font()
    pages = []
    for address, order_parts in orders(parts).items():
        customer = "、".join(sorted({p.customer for p in order_parts if p.customer}))
        current = Page(address, "", customer)
        available = TOP - BOTTOM

        def new_page():
            nonlocal current, available
            if current.rows:
                pages.append(current)
            current = Page(address, "", customer)
            available = TOP - BOTTOM

        for room_name, room_parts in rooms(order_parts).items():
            # 与详细版页眉一致，极长房间名省略；材料信息完整换行。
            def room_heading(continued=False):
                text = f"房间：{room_name}" + ("（续）" if continued else "")
                names = wrap(text, TABLE_W - 12)
                if len(names) > 1:
                    text = names[0]
                    while pdfmetrics.stringWidth(text + "…", FONT, FONT_SIZE) > TABLE_W - 12:
                        text = text[:-1]
                    text += "…"
                r = row(text, material=True)
                r.room_header = True
                return r

            def add_room(continued=False):
                nonlocal available
                r = room_heading(continued)
                current.rows.append(r)
                available -= r.height

            summaries = [row(material_heading(mp), material=True) for mp in materials(room_parts).values()]
            room_height = room_heading().height
            if available < room_height + min(summaries[0].height, TOP - BOTTOM - room_height):
                new_page()
            add_room()
            for r in summaries:
                if r.height > available and r.height <= TOP - BOTTOM - room_height:
                    new_page()
                    add_room(True)
                while r.height > available:
                    n = int((available - 8) // 13)
                    if n > 0:
                        current.rows.append(ReportRow(r.names[:n], n * 13 + 8, material=True))
                        r = ReportRow(r.names[n:], max(ROW_MIN, (len(r.names) - n) * 13 + 8), material=True)
                    new_page()
                    add_room(True)
                current.rows.append(r)
                available -= r.height
        def add_summary_section(title, texts, gap=0):
            nonlocal available
            heading = row(title, material=True)
            heading.room_header = True
            heading.section_header = True
            entries = [row(text, material=True) for text in texts]
            total_height = heading.height + sum(r.height for r in entries)
            required = total_height if total_height <= TOP - BOTTOM else heading.height + min(entries[0].height, TOP - BOTTOM - heading.height)
            if available < required + gap:
                new_page()
                gap = 0
            if gap and current.rows:
                current.rows.append(ReportRow([], gap, material=True, spacer=True))
                available -= gap

            def add_heading(continued=False):
                nonlocal available
                h = row(title + ("（续）" if continued else ""), material=True)
                h.room_header = True
                h.section_header = True
                current.rows.append(h)
                available -= h.height

            add_heading()
            for r in entries:
                if r.height > available and r.height <= TOP - BOTTOM - heading.height:
                    new_page()
                    add_heading(True)
                while r.height > available:
                    n = int((available - 8) // 13)
                    if n > 0:
                        current.rows.append(ReportRow(r.names[:n], n * 13 + 8, material=True))
                        r = ReportRow(r.names[n:], max(ROW_MIN, (len(r.names) - n) * 13 + 8), material=True)
                    new_page()
                    add_heading(True)
                current.rows.append(r)
                available -= r.height

        thickness_counts = Counter()
        for part in order_parts:
            thickness_counts[part.thickness] += part.quantity
        thicknesses = [Decimal(18), Decimal(9)]
        thicknesses += sorted((t for t in thickness_counts if t not in thicknesses), reverse=True)
        thickness_text = " / ".join(f"{fmt(t)}mm {thickness_counts[t]}块" for t in thicknesses)
        processes = process_totals(order_parts)
        process_text = " / ".join(f"{name} {count}块" for name, count in processes.items()) or "无特殊工艺标记"
        add_summary_section("件数汇总", [f"厚度汇总：{thickness_text}", f"特殊工艺：{process_text}"], gap=12)
        grouped_processes = process_totals_by_material(order_parts)
        if grouped_processes:
            material_process_rows = [
                f"{material} · {color}：" + " / ".join(f"{name} {count}块" for name, count in counts.items())
                for (material, color), counts in grouped_processes.items()]
            add_summary_section("特殊工艺 · 按板材类型和花色", material_process_rows, gap=12)
        if current.rows:
            pages.append(current)
    return pages


def paginate(parts: list[Part], options: ReportOptions) -> list[Page]:
    if options.simple:
        return paginate_simple(parts)
    register_font()
    pages = []
    for address, order_parts in orders(parts).items():
        for room_name, room_parts in rooms(order_parts).items():
            room_pages = []
            customer = "、".join(sorted({p.customer for p in room_parts if p.customer}))
            current = Page(address, room_name, customer)
            available = TOP - BOTTOM

            def new_page():
                nonlocal current, available
                if current.rows:
                    room_pages.append(current)
                current = Page(address, room_name, customer)
                available = TOP - BOTTOM

            for (material, color, thickness), material_parts in materials(room_parts).items():
                heading = material_heading(material_parts)
                heading_row = row(heading, material=True)
                if options.summary_9mm and thickness == Decimal(9):
                    # 9mm 只保留材料行里的数量和面积，不删除参与统计的板件。
                    heading_row.height = max(17, len(heading_row.names) * 13 + 4)
                    if heading_row.height > available:
                        new_page()
                    while heading_row.height > available:
                        n = max(1, int((available - 4) // 13))
                        current.rows.append(ReportRow(heading_row.names[:n], n * 13 + 4, material=True))
                        heading_row = ReportRow(heading_row.names[n:], max(17, (len(heading_row.names) - n) * 13 + 4), material=True)
                        new_page()
                    current.rows.append(heading_row)
                    available -= heading_row.height
                    continue
                lines = group_lines(material_parts, options.merge)
                first = row(lines[0].text(options.cabinet), lines[0].quantity, "")
                # 保证材料标题至少与第一行板件一起出现。
                if available < heading_row.height + min(first.height, 73):
                    new_page()
                current.rows.append(heading_row)
                available -= heading_row.height
                for line in lines:
                    p = line.parts[0]
                    r = row(line.text(options.cabinet), line.quantity, f"{fmt(p.length)}*{fmt(p.width)}")
                    if r.height > available:
                        new_page()
                        continued = row(heading + "（续）", material=True)
                        current.rows.append(continued)
                        available -= continued.height
                    # 极长的合并名称分段跨页，后续段数量留空，防止被误计两次。
                    while r.height > available:
                        n = max(1, int((available - 8) // 13))
                        section = ReportRow(r.names[:n], n * 13 + 8, r.quantity, r.size)
                        current.rows.append(section)
                        r = ReportRow(r.names[n:], max(ROW_MIN, (len(r.names) - n) * 13 + 8), "", "续上页")
                        new_page()
                        continued = row(heading + "（续）", material=True)
                        current.rows.append(continued)
                        available -= continued.height
                    current.rows.append(r)
                    available -= r.height
            if current.rows:
                room_pages.append(current)
            for i, p in enumerate(room_pages, 1):
                p.room_page, p.room_pages = i, len(room_pages)
            pages.extend(room_pages)
    return pages


def fit(c, text, x, y, width, size=9, align="left"):
    lines = wrap(text, width, size)
    if len(lines) > 1:
        text = lines[0][:-1] + "…"
    c.setFont(FONT, size)
    if align == "right":
        c.drawRightString(x, y, text)
    elif align == "center":
        c.drawCentredString(x, y, text)
    else:
        c.drawString(x, y, text)


def draw_metadata(c, address, customer, right_text):
    """同一行显示地址、可选客户和合计/房间，给右侧信息独立宽度。"""
    size, gap, y = 9, 14, PAGE_H - 53
    right_width = min(pdfmetrics.stringWidth(right_text, FONT, size), TABLE_W * .43)
    left_width = TABLE_W - right_width - gap
    if customer:
        customer_text = f"客户：{customer}"
        customer_width = min(pdfmetrics.stringWidth(customer_text, FONT, size), left_width * .45)
        address_width = left_width - customer_width - gap
        fit(c, f"地址：{address}", LEFT, y, address_width, size)
        fit(c, customer_text, LEFT + address_width + gap, y, customer_width, size)
    else:
        fit(c, f"地址：{address}", LEFT, y, left_width, size)
    fit(c, right_text, RIGHT, y, right_width, size, "right")


def pdf_bytes(parts, options=ReportOptions()) -> bytes:
    if not parts:
        raise ValueError("没有可导出的板件")
    pages = paginate(parts, options)
    output = io.BytesIO()
    c = canvas.Canvas(output, pagesize=A4, pageCompression=1)
    report_title = (options.title.strip() or "产品物料单") + ("（简版）" if options.simple else "")
    c.setTitle(report_title)
    c.setAuthor("料单工坊")
    date = datetime.now(timezone(timedelta(hours=8))).strftime("%Y年%m月%d日")
    for page_index, p in enumerate(pages, 1):
        c.setFillColorRGB(0, 0, 0)
        title = wrap(report_title, TABLE_W, 18)
        c.setFont(FONT, 18)
        c.drawCentredString(PAGE_W / 2, PAGE_H - 34, title[0])
        if options.simple:
            address_parts = [part for part in parts if part.address == p.address]
            total_quantity = sum(part.quantity for part in address_parts)
            total_area = sum((part.area for part in address_parts), Decimal(0))
            right_text = f"合计：{total_quantity}块 / {total_area:.3f}㎡"
        else:
            right_text = f"房间：{p.room}"
        draw_metadata(c, p.address, p.customers, right_text)
        y = TOP + ROW_MIN
        c.setFillColorRGB(*HEADER_COLOR)
        c.rect(LEFT, TOP, TABLE_W, ROW_MIN, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        headers = [(LEFT + NAME_W / 2, "板件名称 / 材料"),
                   (LEFT + NAME_W + QTY_W / 2, "数量"),
                   (RIGHT - (TABLE_W - NAME_W - QTY_W) / 2, "开料尺寸(mm)" if options.mode == "cut" else "成品尺寸(mm)")]
        if options.simple:
            headers = [(PAGE_W / 2, "材料汇总")]
        c.setFont(FONT, 9)
        for x, label in headers:
            c.drawCentredString(x, TOP + 6, label)
        c.setLineWidth(.45)
        c.setStrokeColorRGB(.18, .18, .18)
        c.rect(LEFT, TOP, TABLE_W, ROW_MIN, fill=0)
        y = TOP
        for r in p.rows:
            if r.spacer:
                y -= r.height
                continue
            if r.material:
                c.setFillColorRGB(*(HEADER_COLOR if r.section_header else ((.87, .90, .94) if r.room_header else (.94, .95, .95))))
                c.rect(LEFT, y - r.height, TABLE_W, r.height, fill=1, stroke=0)
            c.setFillColorRGB(0, 0, 0)
            c.rect(LEFT, y - r.height, TABLE_W, r.height, fill=0)
            if not r.material:
                for x in (LEFT + NAME_W, LEFT + NAME_W + QTY_W):
                    c.line(x, y, x, y - r.height)
            c.setFont(FONT, FONT_SIZE)
            if r.section_header:
                c.setFillColorRGB(1, 1, 1)
            for i, text in enumerate(r.names):
                if r.section_header:
                    c.drawCentredString(PAGE_W / 2, y - 13 - 13 * i, text)
                else:
                    c.drawString(LEFT + 6, y - 13 - 13 * i, text)
            if not r.material:
                center_y = y - r.height / 2 - 3
                c.drawCentredString(LEFT + NAME_W + QTY_W / 2, center_y, r.quantity)
                c.drawCentredString(RIGHT - (TABLE_W - NAME_W - QTY_W) / 2, center_y, r.size)
            y -= r.height
        c.setFillColorRGB(.25, .25, .25)
        c.setFont(FONT, 8)
        if options.simple:
            c.drawString(LEFT, 32, "面积按开料尺寸计算" if options.mode == "cut" else "面积按成品尺寸计算")
        else:
            c.drawString(LEFT, 32, f"房间第{p.room_page}页/共{p.room_pages}页")
        c.drawCentredString(PAGE_W / 2, 32, f"第{page_index}页 / 共{len(pages)}页")
        c.drawRightString(RIGHT, 32, f"打印日期：{date}")
        c.showPage()
    c.save()
    return output.getvalue()


def safe_filename(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")[:110] or "未命名地址"
    if re.match(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", value, re.I):
        value = "_" + value
    return value


def unique_path(folder: Path, stem: str, suffix: str) -> Path:
    path = folder / (stem + suffix)
    i = 2
    while path.exists():
        path = folder / (f"{stem} ({i})" + suffix)
        i += 1
    return path


def atomic_write(path: Path, content: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".tmp") as f:
            name = f.name
            f.write(content)
        os.replace(name, path)
    finally:
        if name and Path(name).exists():
            Path(name).unlink()


def export_pdfs(parts, folder, options=ReportOptions()) -> list[Path]:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    result = []
    for address, order_parts in orders(parts).items():
        path = unique_path(folder, safe_filename(address) + ("_简版料单" if options.simple else "_料单"), ".pdf")
        atomic_write(path, pdf_bytes(order_parts, options))
        result.append(path)
    return result


def source_output_folders(parts) -> dict[str, Path]:
    """同地址合并为一份，保存到第一份实际参与生成的 JSON 的文件夹。"""
    return {address: Path(group[0].source).resolve().parent for address, group in orders(parts).items()}


def export_csv(parts, path: Path):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["地址", "订单号", "房间", "柜体", "板件名称", "板件编号", "基材", "花色", "厚度(mm)",
        "长度(mm)", "宽度(mm)", "数量", "面积(㎡)", "封边", "见光边", "纹理", "异形", "工艺备注", "源文件", "原始记录序号"])
    for p in parts:
        values = [p.address, p.order_no, p.room, p.cabinet, p.name, p.identifier, p.material, p.color,
            fmt(p.thickness), fmt(p.length), fmt(p.width), p.quantity, f"{p.area:.6f}", p.edge,
            p.light_edge, p.grain, "是" if p.special else "否", "；".join(p.notes), p.source, p.row]
        # CSV 中的外部文本不作为电子表格公式执行。
        writer.writerow(["'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v for v in values])
    atomic_write(Path(path), output.getvalue().encode("utf-8-sig"))
