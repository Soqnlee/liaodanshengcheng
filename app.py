from __future__ import annotations

import argparse
from pathlib import Path
import sys
import traceback


def cli():
    from material_app.model import combine, discover, parse_file
    from material_app.report import ReportOptions, export_csv, export_pdfs
    parser = argparse.ArgumentParser(description="料单工坊：将 NC 导出 JSON 转为 PDF 料单")
    parser.add_argument("--input", nargs="+", required=True, help="JSON 文件或文件夹，可填写多个")
    parser.add_argument("--output", default="料单输出", help="输出目录")
    parser.add_argument("--all-parts", action="store_true", help="包含 JSON 中未选中的板件")
    parser.add_argument("--keep-duplicates", action="store_true", help="保留重复板件并累加数量")
    parser.add_argument("--cut-size", action="store_true", help="使用开料尺寸")
    parser.add_argument("--no-merge", action="store_true", help="板件分别成行")
    parser.add_argument("--show-cabinet", action="store_true", help="板件名称前显示柜体")
    parser.add_argument("--simple", action="store_true", help="生成仅含材料汇总的简版料单")
    parser.add_argument("--show-9mm-details", action="store_true", help="详细版列出 9mm 板件明细（默认只显示汇总）")
    parser.add_argument("--title", default="产品物料单")
    parser.add_argument("--csv", action="store_true", help="同时导出原始板件明细 CSV")
    args = parser.parse_args()
    try:
        sources = [parse_file(p) for p in discover(args.input)]
        dataset = combine(sources, not args.all_parts, not args.keep_duplicates, "cut" if args.cut_size else "finished")
        if not dataset.parts:
            raise ValueError("没有可导出的板件")
        options = ReportOptions(args.title, not args.no_merge, args.show_cabinet, "cut" if args.cut_size else "finished", args.simple,
            summary_9mm=not args.show_9mm_details)
        paths = export_pdfs(dataset.parts, args.output, options)
        if args.csv:
            from material_app.report import unique_path
            export_csv(dataset.parts, unique_path(Path(args.output), "板件明细", ".csv"))
        if sys.stdout:
            for path in paths:
                print(path.resolve())
            print(f"共 {len(paths)} 份料单，{dataset.quantity} 块，{dataset.area:.3f} ㎡，去重 {dataset.duplicates} 块，排除未选中 {dataset.unselected} 块")
        return 0
    except Exception as e:
        if sys.stderr:
            print(f"生成失败：{e}", file=sys.stderr)
        return 1


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--check-runtime":
        from material_app.diagnostics import check_runtime
        return check_runtime(sys.argv[2], sys.argv[3])
    if len(sys.argv) > 1:
        return cli()
    try:
        from material_app.gui import main as gui_main
        return gui_main()
    except Exception:
        log_dir = Path.home() / "AppData/Local/MaterialWorkshop"
        log_dir.mkdir(parents=True, exist_ok=True)
        log = log_dir / "error.log"
        log.write_text(traceback.format_exc(), encoding="utf-8")
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, f"软件启动失败，请查看日志：\n{log}", "料单工坊", 0x10)
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
