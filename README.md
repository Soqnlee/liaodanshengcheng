# 料单工坊

把柜柜 / 云排版 NC 导出包中的 JSON 转成 A4 PDF 料单的 Windows 桌面软件。

面向最终用户的操作说明见 [使用说明.md](使用说明.md)。本文档面向开发者。

## 功能概览

- 导入一个或多个 NC 导出 JSON，按地址、房间分组，勾选需要的房间。
- 生成详细版或简版 PDF 料单，PDF 保存在 JSON 所在文件夹。
- 可选导出原始板件明细 CSV（UTF-8 BOM，Excel / WPS 可直接打开）。
- 图形界面和命令行两种入口，共用同一套解析与统计逻辑。

## 环境要求

- Windows 10 / 11
- Python 3.12（开发环境使用 3.12.10）
- 依赖：PySide6、ReportLab（见 [requirements.txt](requirements.txt)）

## 本地运行

双击 [启动开发版.bat](启动开发版.bat) 启动。它会调用 `.venv\Scripts\pythonw.exe`，所以需要先完成一次环境安装（见下一节）。

也可以直接运行：

```bash
python app.py
```

不带参数时启动图形界面。

## 安装开发环境

```bash
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

`requirements-dev.txt` 包含运行依赖、PyInstaller 和 pytest。

## 命令行用法

```bash
python app.py --input <JSON 文件或文件夹> [更多参数]
```

常用参数：

| 参数 | 说明 |
| --- | --- |
| `--input` | JSON 文件或文件夹，可填写多个（必填） |
| `--output` | 输出目录，默认 `料单输出` |
| `--simple` | 生成仅含材料汇总的简版 |
| `--csv` | 同时导出原始板件明细 CSV |
| `--all-parts` | 包含 JSON 中 `isSelected=false` 的板件 |
| `--keep-duplicates` | 保留重复板件并累加数量 |
| `--cut-size` | 使用开料尺寸，而不是成品尺寸 |
| `--no-merge` | 板件分别成行，不合并相同规格 |
| `--show-cabinet` | 板件名称前显示柜体 |
| `--show-9mm-details` | 详细版列出 9mm 板件明细（默认只显示汇总） |
| `--title` | 料单标题，默认「产品物料单」 |

完整参数以 `python app.py --help` 为准。

另有一个内部参数 `--check-runtime`，供打包后的运行环境自检使用。

## 测试

```bash
.venv\Scripts\python.exe -m pytest -q
```

`tests/test_material.py` 中读取 `~/Desktop/NC文件汇总` 下真实 JSON 的用例，在该目录不存在时会自动跳过。这些数据不在仓库中。

## 质检脚本

[tools/](tools/) 下的脚本依赖同一批本地数据，仅用于开发者自查：

- `qa_data.py`：核对桌面上全部 JSON 的材料统计。
- `qa_gui.py`：离屏运行界面流程并保存截图。
- `prepare_font.py`：从可变字体生成 PDF 可嵌入的静态字体，仅在更新字体时使用。

## 打包

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

脚本会按顺序执行：

1. 若 `.venv` 不存在则创建并安装依赖。
2. 运行测试，失败则中止。
3. 用 PyInstaller 打包为单个 `料单工坊.exe`。
4. 输出到 `发布\v<版本号>\`，并复制使用说明、开源组件说明和字体许可。

版本号来自 [material_app/__init__.py](material_app/__init__.py) 中的 `__version__`。

## 目录结构

```
app.py                 入口：命令行或图形界面
material_app/
  model.py             JSON 解析、去重、统计
  report.py            PDF 与 CSV 生成
  gui.py               图形界面（PySide6）
  desktop.py           调用 Microsoft Edge 打开导出的 PDF
  diagnostics.py       运行环境自检
tests/                 pytest 测试
tools/                 质检与字体准备脚本
assets/                字体、图标、SVG 和许可文件
build.ps1              测试 + 打包脚本
```

## 字体与许可

中文字体为 Noto Sans SC，许可证见 [assets/OFL.txt](assets/OFL.txt)。第三方组件清单见 [开源组件说明.txt](开源组件说明.txt)。
