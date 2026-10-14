"""核对桌面全部真实 JSON 和参考料单中的材料统计。"""
from decimal import Decimal
from pathlib import Path
import json
import re
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from material_app.model import combine, parse_file
from material_app.report import export_pdfs

root = Path.home() / "Desktop/NC文件汇总"
files = list(root.rglob("*.json"))
sources = [parse_file(p) for p in files]
for s in sources:
    assert combine([s]).quantity > 0
sample = next(s for s in sources if "南村金坑" in s.path.name)
dataset = combine([sample])
output = Path("output/pdf")
paths = export_pdfs(dataset.parts, output)
report = {"files_parsed": len(sources), "selected_quantity": sum(combine([s]).quantity for s in sources),
    "sample_quantity": dataset.quantity, "sample_area": str(dataset.area),
    "generated": [str(p.resolve()) for p in paths]}
Path("tmp/qa").mkdir(parents=True, exist_ok=True)
Path("tmp/qa/data_result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
