"""对发布版运行环境做离屏验证；不影响普通桌面使用。"""
from pathlib import Path
from dataclasses import replace
import json
import os
import sys
import traceback


def check_runtime(sample, output):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QSettings, QSize, QTimer
    from PySide6.QtWidgets import QApplication
    from .gui import MainWindow, PreviewDialog, configure_application
    from .report import export_pdfs
    from .model import process_totals, process_totals_by_material
    from .desktop import find_edge
    from .report import source_output_folders

    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    configure_application(app)
    window = MainWindow(QSettings(str(output / "settings.ini"), QSettings.Format.IniFormat))
    window.show()
    monitor = QTimer()
    result = {"ok": False}

    def finish(code):
        monitor.stop()
        (output / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        window.close()
        app.exit(code)

    def ready():
        if window.busy:
            return
        monitor.stop()
        try:
            if window.data_error or not window.dataset.parts:
                raise ValueError(window.data_error or "导入没有得到有效板件")
            window.grab().save(str(output / "window.png"))
            preview = window.make_preview()
            assert preview.pdf_doc.pageCount() > 0
            image = preview.pdf_doc.render(0, QSize(700, 990))
            assert not image.isNull(), "PDF 渲染失败"
            image.save(str(output / "pdf.png"))
            result.update(ok=True, quantity=window.dataset.quantity, area=str(window.dataset.area),
                pages=preview.pdf_doc.pageCount(), records=len(window.dataset.parts),
                rooms=window.room_tree.topLevelItemCount(), chooser=window.import_btn.text(),
                address_column_visible=not window.room_tree.isColumnHidden(1),
                address_column_title=window.room_tree.headerItem().text(1),
                window_width=window.width(), window_height=window.height())
            assert window.all_rooms.isChecked() and window.all_rooms.isEnabled()
            assert window.export_btn.text() == "生成详细版"
            result.update(select_all=window.all_rooms.text(), detailed_button=window.export_btn.text(),
                source_info=window.source_info.text(), output_mode="JSON所在文件夹",
                output_folders={a: str(folder) for a, folder in source_output_folders(window.checked_parts()).items()},
                edge_executable=str(find_edge()), summary_9mm=window.options.summary_9mm)
            preview.format_combo.setCurrentIndex(1)
            assert preview.options.simple and "简版" in preview.windowTitle()
            preview.format_combo.setCurrentIndex(0)
            assert not preview.options.simple and "详细版" in preview.windowTitle()
            preview.accept()
            preview.deleteLater()
            simple_options = replace(window.options, simple=True)
            simple = PreviewDialog(window.checked_parts(), simple_options, window)
            assert simple.pdf_doc.pageCount() > 0
            simple_image = simple.pdf_doc.render(0, QSize(900, 1273))
            assert not simple_image.isNull(), "简版 PDF 渲染失败"
            simple_image.save(str(output / "simple-pdf.png"))
            text = "\n".join(simple.pdf_doc.getAllText(i).text() for i in range(simple.pdf_doc.pageCount()))
            assert "材料汇总" in text and "板件名称" not in text and "成品尺寸(mm)" not in text
            first_address = next(iter(simple.order_parts))
            address_parts = simple.order_parts[first_address]
            if not any(part.customer for part in address_parts):
                assert "客户：" not in text
            assert "件数汇总" in text
            thickness_counts = {str(t): sum(p.quantity for p in address_parts if p.thickness == t) for t in (18, 9)}
            for t, count in thickness_counts.items():
                assert f"{t}mm {count}块" in text
            counts = process_totals(address_parts)
            for process, count in counts.items():
                assert f"{process} {count}块" in text
            grouped = process_totals_by_material(address_parts)
            if grouped:
                assert "按板材类型和花色" in text
                for (material, color), group_counts in grouped.items():
                    assert f"{material} · {color}：" in text
            result.update(simple_processes_by_material=[dict(material=m, color=color, processes=counts)
                for (m, color), counts in grouped.items()])
            result.update(simple_thickness_totals=thickness_counts, simple_process_totals=counts)
            result.update(simple_button=window.simple_btn.text(), simple_pages=simple.pdf_doc.pageCount(),
                simple_files=[str(p) for p in export_pdfs(window.checked_parts(), output / "简版示例", simple_options)])
            simple.accept()
            simple.deleteLater()
            finish(0)
        except Exception:
            result["error"] = traceback.format_exc()
            finish(1)

    monitor.timeout.connect(ready)
    monitor.start(100)
    window.import_paths([sample])
    return app.exec()
