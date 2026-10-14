"""验证简洁界面的实际操作流程，并保存截图。"""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from pathlib import Path
from decimal import Decimal
import json
import sys
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import Qt, QSettings, QSize
from PySide6.QtPdf import QPdfDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QTabWidget
from material_app.gui import MainWindow, SettingsDialog, configure_application
from material_app.model import materials, process_totals, process_totals_by_material
from material_app.report import export_csv

app = QApplication([])
configure_application(app)
output = Path("tmp/simple-qa").resolve()
output.mkdir(parents=True, exist_ok=True)
settings = QSettings(str(output / "settings.ini"), QSettings.Format.IniFormat)
settings.clear()
settings.setValue("output", str(output / "旧保存位置"))  # 旧版本的路径不能覆盖现在的同目录规则。
edge_patch = patch("material_app.gui.open_in_edge")
edge_open = edge_patch.start()
w = MainWindow(settings=settings)
w.show()
app.processEvents()
w.grab().save(str(output / "empty.png"))
assert not w.export_btn.isEnabled()
assert not w.simple_btn.isEnabled()
assert w.import_btn.text() == "选择 JSON"
assert not hasattr(w, "folder_btn") and not hasattr(w, "choose_folder")
assert w.room_tree.isColumnHidden(1)
assert w.width() == 660
assert not w.all_rooms.isEnabled()
assert w.options.summary_9mm
assert w.simple_btn.text() == "生成简版" and w.export_btn.text() == "生成详细版"

original_sample = next((Path.home() / "Desktop/NC文件汇总").rglob("*南村金坑*.json"))
sample = output / "input/订单.json"
sample.parent.mkdir(parents=True, exist_ok=True)
sample.write_bytes(original_sample.read_bytes())
def wait_job():
    for _ in range(1000):
        QTest.qWait(20)
        if not w.busy:
            app.processEvents()
            return
    raise AssertionError("文件处理任务未结束")

w.import_paths([str(sample)])
wait_job()
assert w.dataset.quantity == 378
assert w.room_tree.topLevelItemCount() == 7
assert [w.room_tree.headerItem().text(i) for i in range(3)] == ["房间名称", "所属地址", "板件数量"]
assert not w.room_tree.isColumnHidden(1)
assert w.width() == 800
assert all(w.room_tree.topLevelItem(i).childCount() == 0 for i in range(7))
assert len(w.checked_parts()) == 378
assert w.export_btn.isEnabled()
assert w.all_rooms.checkState() == Qt.CheckState.Checked
w.grab().save(str(output / "selected.png"))

# 列显示按不同地址的数量判断：单地址隐藏，多个地址显示。
raw = json.loads(sample.read_text(encoding="utf-8-sig"))
one_address = next(row["address"] for row in raw["layoutData"] if row["address"].endswith("410房"))
raw["layoutData"] = [row for row in raw["layoutData"] if row["address"] == one_address]
single = output / "single-address.json"
single.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
w.import_paths([str(single)])
wait_job()
assert w.room_tree.isColumnHidden(1)
assert w.room_tree.topLevelItemCount() == 4 and w.dataset.quantity == 178
assert w.width() == 660
assert "地址：" in w.source_info.text() and one_address in w.source_info.toolTip()
w.grab().save(str(output / "single-address.png"))

# 两个 JSON 仍属同一地址时也隐藏，避免把文件数误当成地址数。
copy = output / "single-address-copy.json"
copy.write_bytes(single.read_bytes())
w.import_paths([str(single), str(copy)])
wait_job()
assert len(w.sources) == 2 and w.room_tree.isColumnHidden(1)
assert w.dataset.quantity == 178
w.import_paths([str(sample)])
wait_job()
assert not w.room_tree.isColumnHidden(1) and w.dataset.quantity == 378

# 点行中间也可以勾选，无需准确点中方框；点方框不能切换两次。
first = w.room_tree.topLevelItem(0)
first_key = tuple(first.data(0, Qt.ItemDataRole.UserRole))
assert first_key[0].endswith("410房") and first_key[1] == "20260334-1"
assert first.text(0) == first_key[1] and first.text(1) == first_key[0]
point = w.room_tree.visualItemRect(first).center()
QTest.mouseClick(w.room_tree.viewport(), Qt.MouseButton.LeftButton, pos=point)
assert len(w.checked_parts()) == 290
assert w.all_rooms.checkState() == Qt.CheckState.PartiallyChecked
assert all(w.room_tree.topLevelItem(i).checkState(0) == Qt.CheckState.Checked for i in range(1, 7))
QTest.mouseClick(w.room_tree.viewport(), Qt.MouseButton.LeftButton, pos=point)
assert len(w.checked_parts()) == 378
box_point = w.room_tree.visualItemRect(first).topLeft()
box_point.setX(20)
box_point.setY(point.y())
QTest.mouseClick(w.room_tree.viewport(), Qt.MouseButton.LeftButton, pos=box_point)
assert len(w.checked_parts()) == 290
QTest.mouseClick(w.room_tree.viewport(), Qt.MouseButton.LeftButton, pos=box_point)
assert len(w.checked_parts()) == 378
w.check_rooms(False)
assert not w.export_btn.isEnabled()
assert not w.simple_btn.isEnabled()
assert not w.preview_btn.isEnabled()
w.check_rooms(True)
QTest.mouseClick(w.all_rooms, Qt.MouseButton.LeftButton)
assert not w.checked_parts() and w.all_rooms.checkState() == Qt.CheckState.Unchecked
QTest.mouseClick(w.all_rooms, Qt.MouseButton.LeftButton)
assert len(w.checked_parts()) == 378 and w.all_rooms.checkState() == Qt.CheckState.Checked
w.room_tree.topLevelItem(0).setCheckState(0, Qt.CheckState.Unchecked)
QTest.mouseClick(w.all_rooms, Qt.MouseButton.LeftButton)
assert len(w.checked_parts()) == 378 and w.all_rooms.checkState() == Qt.CheckState.Checked

# 预览仍按地址切换，当前房间对应的地址应先显示。
current = w.room_tree.topLevelItem(4)
current_address = current.data(0, Qt.ItemDataRole.UserRole)[0]
w.room_tree.setCurrentItem(current)

preview = w.make_preview()
preview.show()
QTest.qWait(200)
assert preview.order_combo.count() == 2
assert preview.order_combo.currentText() == current_address
assert preview.pdf_doc.pageCount() > 0
preview.grab().save(str(output / "preview.png"))
detail_pages = preview.pdf_doc.pageCount()
preview.format_combo.setCurrentIndex(1)
QTest.qWait(50)
assert preview.options.simple and preview.pdf_doc.pageCount() < detail_pages
assert "简版" in preview.windowTitle() and not w.options.simple
assert "件数汇总" in preview.pdf_doc.getAllText(preview.pdf_doc.pageCount()-1).text()
preview.grab().save(str(output / "preview-simple.png"))
for i in range(10):
    preview.order_combo.setCurrentIndex(i % 2)
    preview.format_combo.setCurrentIndex(i % 2)
    QTest.qWait(10)
    assert preview.pdf_doc.pageCount() > 0
preview.accept()
preview.deleteLater()

dialog = SettingsDialog(w)
dialog.show()
app.processEvents()
dialog.grab().save(str(output / "settings.png"))
assert not hasattr(dialog, "room_tree")
assert dialog.output_edit.isReadOnly() and dialog.output_edit.text() == str(sample.parent)
assert not hasattr(dialog, "choose_output")
assert dialog.summary_9mm.isChecked()
tabs = dialog.findChild(QTabWidget)
assert [tabs.tabText(i) for i in range(tabs.count())] == ["常用设置", "已选 JSON"]
dialog.title_edit.setText("取消的修改")
dialog.file_tree.topLevelItem(0).setCheckState(0, Qt.CheckState.Unchecked)
assert w.options.title == "产品物料单" and len(w.checked_parts()) == 378
dialog.reject()
assert w.options.title == "产品物料单" and len(w.checked_parts()) == 378
dialog.deleteLater()

# 保存设置只应用标题及文件选择，恢复文件后仍在主界面选择房间。
dialog = SettingsDialog(w)
dialog.title_edit.setText("房间料单测试")
dialog.file_tree.topLevelItem(0).setCheckState(0, Qt.CheckState.Unchecked)
dialog.apply_to(w)
assert w.options.title == "房间料单测试" and not w.checked_parts()
assert not w.export_btn.isEnabled()
assert w.room_tree.isColumnHidden(1)
dialog.deleteLater()
dialog = SettingsDialog(w)
dialog.title_edit.setText("产品物料单")
dialog.file_tree.topLevelItem(0).setCheckState(0, Qt.CheckState.Checked)
dialog.apply_to(w)
dialog.deleteLater()
assert len(w.checked_parts()) == 378
assert not w.room_tree.isColumnHidden(1)

# 只选第一个房间，应生成其所属地址的一份 PDF。
w.check_rooms(False)
w.room_tree.topLevelItem(0).setCheckState(0, Qt.CheckState.Checked)
selected_parts = w.checked_parts()
assert len(selected_parts) == 88
assert {(p.address, p.room) for p in selected_parts} == {first_key}
selection_before = dict(w.room_selection)
sources_before = list(w.sources)

# 桌面界面拒绝文件夹，混合选择也必须在修改当前订单前拒绝。
for paths in ([str(sample.parent)], [str(sample), str(sample.parent)]):
    try:
        w.import_paths(paths)
    except ValueError:
        pass
    else:
        raise AssertionError("桌面界面不应导入文件夹")
    assert not w.busy
    assert w.sources == sources_before and w.room_selection == selection_before
    assert len(w.checked_parts()) == 88
with patch.object(QFileDialog, "getOpenFileNames", return_value=([], "")):
    w.choose_files()
assert w.sources == sources_before and w.room_selection == selection_before

w.export()
wait_job()
assert len(w.last_generated) == 1 and w.last_generated[0].exists()
assert w.last_generated[0].parent == sample.parent
assert edge_open.call_args.args[0] == w.last_generated
assert w.preview_btn.text() == "打开料单"
document = QPdfDocument(w)
assert document.load(str(w.last_generated[0].resolve())) == QPdfDocument.Error.None_
assert document.pageCount() > 0
pdf_text = "\n".join(document.getAllText(i).text() for i in range(document.pageCount()))
assert first_key[1] in pdf_text
excluded_rooms = {p.room for p in w.dataset.parts} - {first_key[1]}
assert all(room not in pdf_text for room in excluded_rooms)
document.close()
w.grab().save(str(output / "single-room.png"))

# 简版按钮沿用所勾选房间，汇总数量和面积，不包含板件或规格明细。
QTest.mouseClick(w.simple_btn, Qt.MouseButton.LeftButton)
assert w.busy and not w.simple_btn.isEnabled() and not w.export_btn.isEnabled()
assert not w.all_rooms.isEnabled() and not w.room_tree.isEnabled()
wait_job()
assert w.last_generated[0].parent == sample.parent
assert edge_open.call_args.args[0] == w.last_generated
assert w.all_rooms.isEnabled() and w.room_tree.isEnabled()
assert "简版已生成" in w.footer_title.text()
assert len(w.last_generated) == 1 and "_简版料单" in w.last_generated[0].stem
assert document.load(str(w.last_generated[0].resolve())) == QPdfDocument.Error.None_
simple_text = "\n".join(document.getAllText(i).text() for i in range(document.pageCount()))
assert "（简版）" in simple_text and "材料汇总" in simple_text
assert first_key[1] in simple_text and all(room not in simple_text for room in excluded_rooms)
assert "板件名称" not in simple_text and "成品尺寸(mm)" not in simple_text
assert "件数汇总" in simple_text
for thickness in (18, 9):
    count = sum(p.quantity for p in selected_parts if p.thickness == thickness)
    assert f"{thickness}mm {count}块" in simple_text
for process, count in process_totals(selected_parts).items():
    assert f"{process} {count}块" in simple_text
if process_totals_by_material(selected_parts):
    assert "按板材类型和花色" in simple_text
assert all(p.label not in simple_text and f"{p.length}*{p.width}" not in simple_text for p in selected_parts)
for (material, color, thickness), mp in materials(selected_parts).items():
    assert material in simple_text and color in simple_text
    assert f"{sum(p.quantity for p in mp)}块" in simple_text
    assert f"{sum((p.area for p in mp), Decimal(0)):.3f}㎡" in simple_text
document.render(0, QSize(900, 1273)).save(str(output / "simple-pdf.png"))
document.close()

# 全选房间时仍按两个地址生成两份 PDF。
w.check_rooms(True)
assert len(w.checked_parts()) == 378
w.export()
wait_job()
assert len(w.last_generated) == 2
assert all(p.exists() for p in w.last_generated)
assert all(p.parent == sample.parent for p in w.last_generated)
assert edge_open.call_args.args[0] == w.last_generated
calls_before = edge_open.call_count
w.view_or_open()
assert edge_open.call_count == calls_before + 1 and edge_open.call_args.args[0] == w.last_generated
assert w.preview_btn.text() == "打开料单"
w.grab().save(str(output / "complete.png"))
w.export_simple()
wait_job()
assert len(w.last_generated) == 2 and all("_简版料单" in p.stem for p in w.last_generated)
assert document.load(str(w.last_generated[0].resolve())) == QPdfDocument.Error.None_
assert document.pageCount() == 1
document.close()

# 重新选择文件替换旧单并恢复全部房间，避免累计旧订单。
w.check_rooms(False)
w.room_tree.topLevelItem(0).setCheckState(0, Qt.CheckState.Checked)
w.import_paths([str(sample)])
wait_job()
assert len(w.sources) == 1 and w.room_tree.topLevelItemCount() == 7
assert len(w.checked_parts()) == 378 and not w.last_generated
assert w.preview_btn.text() == "查看料单"

# 不同文件夹中的地址各自保存；没有自定义路径，也不写入桌面示例文件夹。
raw = json.loads(sample.read_text(encoding="utf-8-sig"))
addresses = sorted({row["address"] for row in raw["layoutData"]})
jsons = []
for i, address in enumerate(addresses):
    folder = output / f"不同文件夹/订单{i+1}"
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / "data.json"
    data = dict(raw, layoutData=[row for row in raw["layoutData"] if row["address"] == address])
    file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    jsons.append(file)
w.import_paths([str(p) for p in jsons])
wait_job()
w.export_simple()
wait_job()
assert len(w.last_generated) == 2 and {p.parent for p in w.last_generated} == {p.parent for p in jsons}
assert edge_open.call_args.args[0] == w.last_generated
w.import_paths([str(sample)])
wait_job()

# 设置默认隐藏 9mm 明细；保存、恢复、预览、PDF 和 CSV 范围一致。
fixture = output / "9mm选项/测试.json"
fixture.parent.mkdir(parents=True, exist_ok=True)
template = json.loads(sample.read_text(encoding="utf-8-sig"))["layoutData"][0]
fixture.write_text(json.dumps({"layoutData": [
    dict(template, thick=9, name="九毫米专用板件", partUniqueId="qa-9", plankNum="qa-9-num", amount=4, isSelected=True),
    dict(template, thick=18, name="十八毫米专用板件", partUniqueId="qa-18", plankNum="qa-18-num", amount=2, isSelected=True),
]}, ensure_ascii=False), encoding="utf-8")
w.import_paths([str(fixture)])
wait_job()
assert w.dataset.quantity == 6 and w.options.summary_9mm
w.export()
wait_job()
assert document.load(str(w.last_generated[0])) == QPdfDocument.Error.None_
text = "\n".join(document.getAllText(i).text() for i in range(document.pageCount()))
assert "九毫米专用板件" not in text and "十八毫米专用板件" in text and "9mm / 4块" in text
document.close()
dialog = SettingsDialog(w)
dialog.summary_9mm.setChecked(False)
dialog.apply_to(w)
dialog.deleteLater()
settings.sync()
restored = MainWindow(QSettings(str(output / "settings.ini"), QSettings.Format.IniFormat))
assert not restored.options.summary_9mm
restored.close()
preview = w.make_preview()
assert "九毫米专用板件" in "\n".join(preview.pdf_doc.getAllText(i).text() for i in range(preview.pdf_doc.pageCount()))
preview.accept()
preview.deleteLater()
w.export()
wait_job()
assert document.load(str(w.last_generated[0])) == QPdfDocument.Error.None_
assert "九毫米专用板件" in "\n".join(document.getAllText(i).text() for i in range(document.pageCount()))
document.close()
csv_path = fixture.parent / "板件明细.csv"
export_csv(w.dataset.parts, csv_path)
assert "九毫米专用板件" in csv_path.read_text(encoding="utf-8-sig")
dialog = SettingsDialog(w)
dialog.summary_9mm.setChecked(True)
dialog.reject()
assert not w.options.summary_9mm
dialog.apply_to(w)
dialog.deleteLater()
assert w.options.summary_9mm
w.import_paths([str(sample)])
wait_job()

# 小屏幕仍然能看到并点击主操作按钮。
w.resize(600, 640)
app.processEvents()
w.grab().save(str(output / "small.png"))
assert w.export_btn.isVisible()
assert w.export_btn.mapTo(w.centralWidget(), w.export_btn.rect().bottomRight()).y() < w.centralWidget().height()
for btn in (w.preview_btn, w.simple_btn, w.export_btn):
    assert btn.isVisible() and btn.width() >= btn.minimumSizeHint().width()
    assert btn.mapTo(w.centralWidget(), btn.rect().bottomRight()).x() < w.centralWidget().width()
w.close()
edge_patch.stop()
print("GUI QA passed: source-folder exports, automatic Edge opening, preview, selection, compact window")
