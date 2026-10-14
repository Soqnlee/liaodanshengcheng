from dataclasses import replace
from decimal import Decimal
from pathlib import Path
import json

import pytest

from material_app.model import (DataConflictError, ImportErrorDetail, combine, group_lines,
    parse_file, materials, fmt, special_processes, process_totals, process_totals_by_material)
from material_app.report import (BOTTOM, TOP, ReportOptions, export_csv, export_pdfs,
    paginate, safe_filename, source_output_folders)


def raw(**kwargs):
    result = {"address": "测试工地", "orderNo": "001", "roomName": "房间一", "wardrobeName": "柜A",
        "name": "顶板01", "partUniqueId": "a", "plankNum": "10001", "amount": 1,
        "matCode": "颗粒板", "texture": "暖白", "thick": 18,
        "fullSize": {"width": 420, "height": 1500}, "rect": {"width": 418, "height": 1498},
        "isSelected": True, "specialShape": False, "edgeInfo": "←1↓1→1↑1", "texDir": "normal"}
    result.update(kwargs)
    return result


def source(tmp_path, rows, filename="input.json", encoding="utf-8"):
    path = tmp_path / filename
    path.write_text(json.dumps({"layoutData": rows}, ensure_ascii=False), encoding=encoding)
    return parse_file(path)


def test_finished_cut_decimals_and_quantity(tmp_path):
    s = source(tmp_path, [raw(amount=13, fullSize={"width": 488.5, "height": 746})])
    data = combine([s])
    assert data.quantity == 13
    assert data.parts[0].length == Decimal(746)
    assert data.parts[0].width == Decimal("488.5")
    assert data.area == Decimal("4.737473")
    assert combine([s], mode="cut").parts[0].length == Decimal(1498)
    assert fmt(Decimal("2400").normalize()) == "2400"
    assert fmt(Decimal("488.500")) == "488.5"


def test_supplement_only_selected(tmp_path):
    s = source(tmp_path, [raw(), raw(partUniqueId="b", isSelected=False, amount=4)])
    assert combine([s]).quantity == 1
    assert combine([s]).unselected == 4
    assert combine([s], selected_only=False).quantity == 5


def test_duplicate_and_conflicting_exports(tmp_path):
    first = source(tmp_path, [raw(amount=4)])
    repeated = source(tmp_path, [raw(amount=4)], "again.json")
    assert combine([first, repeated]).quantity == 4
    assert combine([first, repeated]).duplicates == 4
    assert combine([first, repeated], deduplicate=False).quantity == 8
    changed = source(tmp_path, [raw(amount=13)], "changed.json")
    with pytest.raises(DataConflictError, match="10001"):
        combine([first, changed])
    # 不同订单中的同一编号分别计数。
    other = source(tmp_path, [raw(orderNo="002", amount=13)], "other.json")
    assert combine([first, other]).quantity == 17
    same_size_other_board = source(tmp_path, [raw(partUniqueId="b", amount=4)], "same-size.json")
    assert combine([first, same_size_other_board]).quantity == 8


def test_do_not_merge_different_processes(tmp_path):
    rows = [raw(), raw(partUniqueId="b", name="底板01"),
        raw(partUniqueId="c", edgeInfo="←0↓1→1↑1"),
        raw(partUniqueId="d", process_label={"custom_label": ["抽面长边斜切"]}),
        raw(partUniqueId="e", specialShape=True), raw(partUniqueId="f", texDir="reverse")]
    parts = combine([source(tmp_path, rows)]).parts
    lines = group_lines(parts)
    assert len(lines) == 5
    assert sum(line.quantity for line in lines) == 6
    assert any(line.quantity == 2 for line in lines)
    assert any("异形" in line.text() for line in lines)
    assert any("抽面长边斜切" in line.text() for line in lines)


@pytest.mark.parametrize("changes", [dict(amount=0), dict(amount=-1), dict(amount=1.5), dict(thick="NaN"),
    dict(fullSize={"width": 0, "height": 1500}), dict(texture=""), dict(fullSize=None, rect=None)])
def test_invalid_record_rejects_entire_file(tmp_path, changes):
    with pytest.raises(ImportErrorDetail, match="第 2 条"):
        source(tmp_path, [raw(), raw(partUniqueId="b", **changes)])


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "gb18030"])
def test_chinese_encodings(tmp_path, encoding):
    assert source(tmp_path, [raw()], encoding=encoding).parts[0].address == "测试工地"


def test_page_breaks_long_names_and_room_page_numbers(tmp_path):
    rows = [raw(partUniqueId=str(i), name=f"顶板{i:04d}长名称测试", amount=1) for i in range(260)]
    rows += [raw(partUniqueId="other-room", roomName="房间二")]
    parts = combine([source(tmp_path, rows)]).parts
    pages = paginate(parts, ReportOptions())
    assert len(pages) > 2
    assert all(sum(row.height for row in page.rows) <= TOP - BOTTOM + .001 for page in pages)
    assert all(page.rows[0].material for page in pages)
    assert sum(int(r.quantity or 0) for p in pages for r in p.rows) == 261
    assert pages[-1].room_page == pages[-1].room_pages == 1
    assert pages[0].room_page == 1
    assert pages[-2].room_page == pages[-2].room_pages


def test_filename_collision_and_csv_text_safety(tmp_path):
    parts = combine([source(tmp_path, [raw(name="=危险公式", amount=4)])]).parts
    folder = tmp_path / "out"
    first = export_pdfs(parts, folder)[0]
    second = export_pdfs(parts, folder)[0]
    assert first.exists() and second.exists() and first != second
    assert first.read_bytes().startswith(b"%PDF")
    path = folder / "detail.csv"
    export_csv(parts, path)
    assert "'=危险公式" in path.read_text(encoding="utf-8-sig")
    assert safe_filename("CON") == "_CON"
    assert "/" not in safe_filename("地址/含:符号")


def test_simple_report_material_totals_and_separate_files(tmp_path):
    parts = combine([source(tmp_path, [
        raw(name="不会出现在简版的顶板", amount=13, fullSize={"width": 488.5, "height": 746}),
        raw(partUniqueId="b", name="不会出现在简版的底板", amount=2, edgeInfo="另一种封边"),
        raw(partUniqueId="c", roomName="房间二", texture="胡桃", amount=3),
        raw(partUniqueId="d", address="地址二", roomName="房间三", amount=4),
    ])]).parts
    options = ReportOptions(simple=True, cabinet=True, merge=False)
    pages = paginate(parts, options)
    assert len(pages) == 2  # 同地址的房间紧凑排列，不各占一页。
    text = "\n".join(t for page in pages for r in page.rows for t in r.names)
    assert "材料：颗粒板 · 暖白 / 18mm / 15块 / 5.997㎡" in text
    assert "材料：颗粒板 · 胡桃 / 18mm / 3块 / 1.890㎡" in text
    assert all(p.name not in text and p.identifier not in text for p in parts)
    assert all(r.material and not r.quantity and not r.size for page in pages for r in page.rows)
    folder = tmp_path / "out"
    simple = export_pdfs(parts, folder, options)
    detailed = export_pdfs(parts, folder)
    again = export_pdfs(parts, folder, options)
    assert all(p.stem.endswith("_简版料单") for p in simple)
    assert len(set(simple + detailed + again)) == 6
    assert all(p.read_bytes().startswith(b"%PDF") for p in simple + detailed + again)


def test_simple_report_page_breaks_keep_room_context(tmp_path):
    rows = [raw(partUniqueId=str(i), roomName=f"房间{i:03d}", texture=f"花色{i:03d}") for i in range(60)]
    rows += [raw(partUniqueId="long", roomName="最后房间", texture="极长材料名称" * 1300)]
    parts = combine([source(tmp_path, rows)]).parts
    pages = paginate(parts, ReportOptions(simple=True))
    assert len(pages) > 3
    assert all(sum(r.height for r in page.rows) <= TOP - BOTTOM + .001 for page in pages)
    assert all(page.rows[0].room_header for page in pages)
    assert all(any(not r.room_header for r in page.rows) for page in pages)
    text = "".join(t for page in pages for r in page.rows if not r.room_header for t in r.names)
    assert text.count("材料：") == 61  # 跨页不重复材料的数量和面积。
    assert text.count("极长材料名称") == 1300
    for i in range(60):
        assert f"花色{i:03d}" in text


def test_process_aliases_deduplicate_per_board_and_multiply_amount(tmp_path):
    rows = [
        raw(amount=13, name="抽面上斜切", process_label={"custom_label": ["门板上斜切", "下斜切", "铣800牛角拉手"],
            "auto_label": [{"lightSlot": "灯槽"}, {"hingeName": "默认铰链"}]},
            plank_remarks="上斜切；800高牛角拉手", remark="拉灯槽"),
        raw(partUniqueId="b", amount=2, process_label={"custom_label": [{"工艺": "磨倒角"}, "1米高牛角拉手"]}),
        raw(partUniqueId="c", amount=3, name="圆弧层板", specialShape=True,
            process_label={"auto_label": [{"lastCurve": "异形"}]}),
        raw(partUniqueId="d", amount=4, specialFlag="triangle_shape", remark="安装1.2抽之间"),
    ]
    parts = combine([source(tmp_path, rows)]).parts
    assert process_totals(parts) == {"斜切": 13, "牛角": 15, "圆弧": 3, "异形": 3, "灯槽": 13, "磨倒角": 2}
    assert not parts[-1].processes  # 形状标志和普通装配备注不推断成特殊工艺。
    assert special_processes(raw(process_label={"custom_label": "拉海棠角"},
        remark="无需斜切；不要牛角；不做圆弧")) == ("海棠角",)


def test_simple_address_totals_respect_room_scope_and_source_deduplication(tmp_path):
    rows = [
        raw(amount=3, process_label={"custom_label": ["上斜切", "牛角拉手"]}, plank_remarks="上斜切"),
        raw(partUniqueId="b", roomName="房间二", amount=2, process_label={"custom_label": ["下斜切"]}),
        raw(partUniqueId="c", amount=4, thick=9, process_label={"custom_label": ["铣牛角拉手"]}),
        raw(partUniqueId="d", address="地址二", amount=7, thick=25, process_label={"custom_label": ["圆弧"]}),
        raw(partUniqueId="e", amount=100, isSelected=False, process_label={"custom_label": ["上斜切"]}),
    ]
    s = source(tmp_path, rows)
    copy = source(tmp_path, rows, "copy.json")
    parts = combine([s, copy]).parts
    pages = paginate(parts, ReportOptions(simple=True))
    text = lambda address: "\n".join(t for p in pages if p.address == address for r in p.rows for t in r.names)
    first = text("测试工地")
    second = text("地址二")
    assert "18mm 5块" in first and "9mm 4块" in first
    assert "斜切 5块" in first and "牛角 7块" in first and "圆弧 " not in first
    assert "18mm 0块" in second and "9mm 0块" in second and "25mm 7块" in second
    assert "圆弧 7块" in second and "斜切 " not in second
    assert first.index("件数汇总") > first.rindex("材料：")
    assert first.index("特殊工艺：") > first.index("厚度汇总：")
    selected = [p for p in parts if p.address == "测试工地" and p.room == "房间一"]
    selected_text = "\n".join(t for p in paginate(selected, ReportOptions(simple=True)) for r in p.rows for t in r.names)
    assert "18mm 3块" in selected_text and "9mm 4块" in selected_text
    assert "斜切 3块" in selected_text and "牛角 7块" in selected_text
    assert "件数汇总" not in "\n".join(t for p in paginate(parts, ReportOptions()) for r in p.rows for t in r.names)


def test_process_summary_continues_across_pages_without_repeating_quantities(tmp_path):
    processes = [f"特殊加工{i:03d}" for i in range(70)] + ["超长工艺描述" * 1000]
    parts = combine([source(tmp_path, [raw(amount=3, process_label={"custom_label": processes})])]).parts
    pages = paginate(parts, ReportOptions(simple=True))
    assert len(pages) > 3
    assert all(sum(r.height for r in p.rows) <= TOP - BOTTOM + .001 for p in pages)
    assert all(p.rows[0].room_header and len(p.rows) > 1 for p in pages)
    text = "".join(t for p in pages for r in p.rows if not r.room_header for t in r.names)
    for process in processes:
        assert text.count(f"{process} 3块") == 2  # 地址总数和板材花色分组各一次。
    assert text.count("18mm 3块") == 1
    assert text.count("9mm 0块") == 1


def test_compact_totals_and_process_groups_by_material_and_color(tmp_path):
    rows = [
        raw(amount=3, process_label={"custom_label": ["上斜切", "牛角拉手"]}, plank_remarks="上斜切"),
        raw(partUniqueId="b", roomName="房间二", matCode="多层实木", thick=9, amount=2,
            process_label={"custom_label": ["下斜切"]}),
        raw(partUniqueId="c", texture="胡桃", amount=4, process_label={"custom_label": ["铣牛角拉手"]}),
        raw(partUniqueId="d", roomName="房间二", thick=9, amount=5, process_label={"custom_label": ["下斜切"]}),
        raw(partUniqueId="e", amount=20),
        raw(partUniqueId="f", texture="无工艺花色", amount=6),
        raw(partUniqueId="other", address="地址二", amount=70, process_label={"custom_label": ["上斜切"]}),
    ]
    parts = combine([source(tmp_path, rows)]).parts
    selected = [p for p in parts if p.address == "测试工地"]
    groups = process_totals_by_material(selected)
    assert groups == {
        ("多层实木", "暖白"): {"斜切": 2},
        ("颗粒板", "暖白"): {"斜切": 8, "牛角": 3},
        ("颗粒板", "胡桃"): {"牛角": 4},
    }
    for process, total in process_totals(selected).items():
        assert sum(counts.get(process, 0) for counts in groups.values()) == total
    pages = paginate(selected, ReportOptions(simple=True))
    report_rows = [r for page in pages for r in page.rows]
    thickness = next(r for r in report_rows if r.names and r.names[0].startswith("厚度汇总："))
    processes = next(r for r in report_rows if r.names and r.names[0].startswith("特殊工艺："))
    assert thickness.names == ["厚度汇总：18mm 33块 / 9mm 7块"]
    assert processes.names == ["特殊工艺：斜切 10块 / 牛角 7块"]
    text = "\n".join(t for r in report_rows for t in r.names)
    grouped_text = text.split("特殊工艺 · 按板材类型和花色", 1)[1]
    assert "多层实木 · 暖白：斜切 2块" in grouped_text
    assert "颗粒板 · 暖白：斜切 8块 / 牛角 3块" in grouped_text
    assert "颗粒板 · 胡桃：牛角 4块" in grouped_text
    assert "无工艺花色" not in grouped_text
    assert "70块" not in grouped_text
    room_one = [p for p in selected if p.room == "房间一"]
    assert process_totals_by_material(room_one) == {
        ("颗粒板", "暖白"): {"斜切": 3, "牛角": 3}, ("颗粒板", "胡桃"): {"牛角": 4}}


def test_summary_gap_is_separate_from_rooms_and_never_starts_a_page(tmp_path):
    parts = combine([source(tmp_path, [raw(), raw(partUniqueId="b", roomName="房间二")])]).parts
    pages = paginate(parts, ReportOptions(simple=True))
    assert len(pages) == 1
    rows = pages[0].rows
    index = next(i for i, r in enumerate(rows) if r.names and r.names[0].startswith("件数汇总"))
    assert rows[index-1].spacer and rows[index-1].height == 12
    assert rows[index-2].names[0].startswith("材料：")
    many = [replace(parts[0], room=f"房间{i:03d}") for i in range(80)]
    pages = paginate(many, ReportOptions(simple=True))
    assert all(not p.rows[0].spacer and not p.rows[-1].spacer for p in pages)
    assert all(sum(r.height for r in p.rows) <= TOP - BOTTOM + .001 for p in pages)


def test_output_folders_follow_part_sources_and_selected_rooms(tmp_path):
    first_dir, second_dir = tmp_path / "第一单", tmp_path / "第二单"
    first_dir.mkdir()
    second_dir.mkdir()
    first = source(first_dir, [raw(address="地址A", amount=4)])
    second = source(second_dir, [raw(address="地址B", amount=5),
        raw(address="地址A", amount=4),
        raw(address="地址A", roomName="房间二", partUniqueId="b", amount=3)])
    parts = combine([first, second]).parts
    folders = source_output_folders(parts)
    assert folders == {"地址A": first_dir, "地址B": second_dir}
    assert sum(p.quantity for p in parts if p.address == "地址A") == 7
    outputs = []
    for address, folder in folders.items():
        outputs += export_pdfs([p for p in parts if p.address == address], folder, ReportOptions(simple=True))
    assert {p.parent for p in outputs} == {first_dir, second_dir}
    assert (first_dir / "地址A_简版料单.pdf").is_file()
    assert (second_dir / "地址B_简版料单.pdf").is_file()
    only_second_room = [p for p in parts if p.address == "地址A" and p.room == "房间二"]
    assert source_output_folders(only_second_room) == {"地址A": second_dir}


def test_9mm_default_summary_hides_details_but_preserves_counts_and_other_thicknesses(tmp_path):
    parts = combine([source(tmp_path, [
        raw(name="九毫米专用板A", thick=9, amount=2, process_label={"custom_label": ["下斜切"]}),
        raw(name="九毫米专用板B", thick="9.0", amount=3, partUniqueId="b"),
        raw(name="九毫米胡桃板", thick=9, amount=4, texture="胡桃", partUniqueId="c"),
        raw(name="十八毫米专用板", thick=18, amount=6, partUniqueId="d"),
        raw(name="九点一毫米板", thick="9.1", amount=7, partUniqueId="e"),
    ])]).parts
    assert ReportOptions().summary_9mm
    pages = paginate(parts, ReportOptions(cabinet=True, merge=False))
    text = "\n".join(t for p in pages for r in p.rows for t in r.names)
    assert "9mm / 5块 / 3.150㎡" in text and "9mm / 4块 / 2.520㎡" in text
    assert all(p.name not in text for p in parts if p.thickness == 9)
    assert "十八毫米专用板" in text and "九点一毫米板" in text
    assert sum(int(r.quantity or 0) for p in pages for r in p.rows) == 13
    full = paginate(parts, ReportOptions(summary_9mm=False, merge=False))
    full_text = "\n".join(t for p in full for r in p.rows for t in r.names)
    assert all(p.name in full_text for p in parts)
    assert sum(int(r.quantity or 0) for p in full for r in p.rows) == 22
    assert paginate(parts, ReportOptions(simple=True)) == paginate(parts, ReportOptions(simple=True, summary_9mm=False))
    csv_path = tmp_path / "板件明细.csv"
    export_csv(parts, csv_path)
    assert all(p.name in csv_path.read_text(encoding="utf-8-sig") for p in parts)
    assert process_totals(parts)["斜切"] == 2


def test_9mm_only_material_groups_page_without_empty_or_orphan_board_rows(tmp_path):
    parts = combine([source(tmp_path, [raw(thick=9, name=f"九毫米{i}", amount=2,
        partUniqueId=str(i), texture=f"花色{i:03d}") for i in range(90)])]).parts
    pages = paginate(parts, ReportOptions())
    assert len(pages) >= 3
    assert all(p.rows and all(r.material for r in p.rows) for p in pages)
    assert all(sum(r.height for r in p.rows) <= TOP - BOTTOM + .001 for p in pages)
    text = "\n".join(t for p in pages for r in p.rows for t in r.names)
    assert text.count("9mm / 2块 / 1.260㎡") == 90
    assert "九毫米" not in text
    assert pages[-1].room_page == pages[-1].room_pages == len(pages)


def test_actual_desktop_examples_if_present():
    root = Path.home() / "Desktop/NC文件汇总"
    files = list(root.rglob("*南村金坑*.json")) if root.exists() else []
    if not files:
        pytest.skip("此电脑没有桌面示例")
    dataset = combine([parse_file(files[0])])
    assert dataset.quantity == 378
    by_order = {address: [p for p in dataset.parts if p.address == address] for address in {p.address for p in dataset.parts}}
    assert sum(p.quantity for p in by_order["南村金坑回迁房1栋410房"]) == 178
    assert sum(p.quantity for p in by_order["南村金坑回迁房1栋802房"]) == 200
    matching = [p for p in dataset.parts if p.address.endswith("410房") and p.room == "20260334-1"
        and p.color == "T3713江川月" and p.thickness == 18]
    assert sum(p.quantity for p in matching) == 65
    assert sum(p.area for p in matching) == Decimal("16.648584")
