"""从 Noto 的开放字体生成可被 PDF 引擎嵌入的静态字体。仅构建时使用。"""
from pathlib import Path
import sys

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "tmp/font-tools"))
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

font = TTFont(root / "assets/NotoSansSC-VF.ttf")
static = instantiateVariableFont(font, {"wght": 400}, inplace=True)
static.save(root / "assets/NotoSansSC-Regular.ttf")
print("NotoSansSC-Regular.ttf created")
