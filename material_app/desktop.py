"""使用本机 Microsoft Edge 查看导出的 PDF。"""
from pathlib import Path
import os
import shutil
import subprocess


def find_edge() -> Path:
    candidates = []
    if os.name == "nt":
        import winreg
        key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe"
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in (0, winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
                try:
                    with winreg.OpenKey(root, key, 0, winreg.KEY_READ | view) as entry:
                        value, _ = winreg.QueryValueEx(entry, "")
                        candidates.append(Path(os.path.expandvars(str(value).strip('"'))))
                except OSError:
                    pass
    for name in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        if os.environ.get(name):
            candidates.append(Path(os.environ[name]) / "Microsoft/Edge/Application/msedge.exe")
    found = shutil.which("msedge.exe")
    if found:
        candidates.append(Path(found))
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError("未找到 Microsoft Edge。料单已保存到 JSON 所在文件夹，可安装 Edge 后再点击「打开料单」。")


def open_in_edge(paths):
    files = [Path(path).resolve() for path in paths]
    if not files:
        return
    if any(not path.is_file() for path in files):
        raise FileNotFoundError("料单文件已被移动或删除，请重新生成。")
    # 参数列表保留中文和空格；所有料单在同一个 Edge 窗口的不同标签页打开。
    return subprocess.Popen([str(find_edge()), "--new-window", *(path.as_uri() for path in files)],
        close_fds=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
