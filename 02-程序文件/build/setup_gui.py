#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fully offline user-level installer wizard.

The portable payload is embedded as a ZIP appended to the end of THIS exe.
At install time the installer reads the ZIP from its own file (self-extracting
archive style) and extracts it to the chosen directory. No network access,
no GitHub, no sibling folder required.

  * PySide6 GUI (no tkinter dependency)
  * Zip-Slip protection
  * --silent / --uninstall / --target CLI compatibility
  * installs a 卸载.bat that calls this exe with --uninstall

No admin rights, no machine-wide registry writes, no services, no drivers,
no network calls of any kind.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

APP_NAME = "Toolbox-All-in-One"
MARKER = ".installed-by-setup"
FORBIDDEN = ("c:\\windows", "c:\\program files", "c:\\program files (x86)", "c:\\users\\default")

PRIVACY_SHORT = (
    "隐私政策摘要 / Privacy\n\n"
    "本程序无账号、无广告、无付费、无遥测：没有注册/登录，不收集手机号邮箱。\n"
    "设置与工具使用统计以匿名 JSON 保存在本机，不含任何身份信息，不上传。\n"
    "安装过程完全离线：发布包已内置在安装程序中，\n"
    "安装器不联网、不访问 GitHub、不上传任何数据。\n"
    "安装仅写入当前用户选择目录，不修改系统级配置。\n"
    "完整政策见安装目录下的 PRIVACY.md 与仓库 PRIVACY.md。\n\n"
    "No account, no ads, no paid tiers, no telemetry. Settings and tool stats\n"
    "are stored locally as anonymous JSON. Nothing is uploaded.\n"
    "The installer is fully offline: the release package is embedded in this\n"
    "executable. It never downloads anything and never accesses GitHub."
)


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _guard(target: Path) -> None:
    low = str(target).lower()
    if any(low.startswith(p) for p in FORBIDDEN):
        raise RuntimeError(f"refusing to operate on a system directory: {target}")
    if target == Path(target.anchor):
        raise RuntimeError("refusing to operate on a drive root")


def _safe_extract(zf: zipfile.ZipFile, dest: Path) -> None:
    """Extract with Zip-Slip protection: every member must stay under dest."""
    root = dest.resolve()
    for info in zf.infolist():
        name = info.filename
        if name.startswith("/") or ".." in Path(name).parts:
            raise RuntimeError(f"unsafe path in archive: {name}")
        target = (dest / name).resolve()
        if target != root and root not in target.parents:
            raise RuntimeError(f"unsafe path in archive: {name}")
        zf.extract(info, dest)


def embedded_archive() -> Path:
    """Return the path of the file that contains the embedded ZIP payload.

    In the frozen exe the ZIP is appended after the PyInstaller archive, so
    the exe itself is a valid self-extracting ZIP container. In source mode,
    a sibling Toolbox-All-in-One-portable.zip is used for testing.
    """
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        # Fail early with a clear message if someone runs the bare exe
        # without the appended payload.
        try:
            with zipfile.ZipFile(exe) as zf:
                if not any(n.startswith(APP_NAME + "/") for n in zf.namelist()):
                    raise RuntimeError("embedded payload not found in installer")
        except zipfile.BadZipFile as exc:
            raise RuntimeError("installer has no embedded payload (bad archive)") from exc
        return exe
    sibling = app_dir() / (APP_NAME + "-portable.zip")
    if not sibling.is_file():
        raise RuntimeError(f"source-mode test requires {sibling}")
    return sibling


def install(target: Path, disable_network: bool = False, privacy_copy: Path | None = None,
            progress=None) -> Path:
    target = target.resolve()
    _guard(target)
    dest = target / APP_NAME
    if dest.exists():
        raise RuntimeError(f"target already exists: {dest}")

    target.mkdir(parents=True, exist_ok=True)
    tmpdir = Path(tempfile.mkdtemp(prefix="toolbox-setup-"))
    try:
        archive = embedded_archive()
        with zipfile.ZipFile(archive) as zf:
            names = zf.namelist()
            root = APP_NAME + "/"
            if not any(n.startswith(root) for n in names):
                raise RuntimeError("embedded archive does not contain Toolbox-All-in-One payload")
            total = sum(1 for n in names if n.startswith(root))
            root_dir = (tmpdir / "payload").resolve()
            for i, info in enumerate(zf.infolist()):
                name = info.filename
                if not name.startswith(root):
                    continue
                if name.startswith("/") or ".." in Path(name).parts:
                    raise RuntimeError(f"unsafe path in archive: {name}")
                out = (tmpdir / "payload" / name).resolve()
                if out != root_dir and root_dir not in out.parents:
                    raise RuntimeError(f"unsafe path in archive: {name}")
                zf.extract(info, tmpdir / "payload")
                if progress and total:
                    progress(i + 1, total)
        payload = tmpdir / "payload" / APP_NAME
        if not payload.is_dir():
            raise RuntimeError("archive does not contain the Toolbox-All-in-One payload folder")
        shutil.copytree(payload, dest)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    (dest / MARKER).write_text("created by setup_gui.py (fully offline embedded edition)\n", encoding="utf-8")
    if disable_network:
        (dest / "network.disabled").write_text("all networked features disabled at install time\n", encoding="utf-8")
    if privacy_copy and privacy_copy.is_file():
        shutil.copyfile(privacy_copy, dest / "PRIVACY.md")
    if not (dest / "PRIVACY.md").exists():
        (dest / "PRIVACY.md").write_text(
            PRIVACY_SHORT + "\n\nFull policy: " +
            "https://github.com/liu123860/Toolbox-All-in-One/blob/main/PRIVACY.md\n",
            encoding="utf-8")

    runner = f'"{Path(sys.executable).resolve()}"'
    uninst = dest / "卸载.bat"
    uninst.write_text(
        '@echo off\r\n'
        f'{runner} --uninstall --target="{target}"\r\n'
        'pause\r\n', encoding="utf-8")
    return dest


def uninstall(target: Path) -> None:
    target = target.resolve()
    _guard(target)
    dest = target / APP_NAME
    if not dest.is_dir():
        raise RuntimeError(f"nothing to uninstall at {dest}")
    if not (dest / MARKER).is_file():
        raise RuntimeError("refusing to delete: this directory was not created by this installer")
    shutil.rmtree(dest)


def run_gui() -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QApplication, QCheckBox, QFileDialog, QLabel, QLineEdit, QMessageBox,
        QProgressBar, QPushButton, QTextEdit, QVBoxLayout, QWidget,
    )

    app = QApplication.instance() or QApplication(sys.argv)
    win = QWidget()
    win.setWindowTitle(APP_NAME + " — 安装 / Install")
    # 安装器窗口图标（onefile 打包后从 _MEIPASS 读取）
    try:
        from PySide6.QtGui import QIcon
        from pathlib import Path
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        ico = base / "toolbox.ico"
        if ico.is_file():
            win.setWindowIcon(QIcon(str(ico)))
    except Exception:
        pass
    win.setMinimumWidth(640)
    lay = QVBoxLayout(win)

    lay.addWidget(QLabel("基本工具集齐工具箱 · 开源版"))
    lay.addWidget(QLabel("完全离线安装：发布包已内置，无需联网。安装仅写入您选择的目录，不需要管理员权限。"))

    privacy = QTextEdit()
    privacy.setReadOnly(True)
    privacy.setPlainText(PRIVACY_SHORT)
    privacy.setMaximumHeight(150)
    lay.addWidget(privacy)

    net = QCheckBox("关闭所有联网功能（天气、AI 助手） / Disable networked features")
    lay.addWidget(net)

    row_path = QLineEdit(str(Path.home() / "AppData" / "Local"))
    lay.addWidget(row_path)

    def choose() -> None:
        p = QFileDialog.getExistingDirectory(win, "选择安装位置")
        if p:
            row_path.setText(p)

    btn_browse = QPushButton("浏览… / Browse")
    btn_browse.clicked.connect(choose)
    lay.addWidget(btn_browse)

    bar = QProgressBar()
    bar.setRange(0, 100)
    bar.setValue(0)
    lay.addWidget(bar)
    status = QLabel("准备安装。官方发布包已内置在本安装程序中，安装过程不联网。")
    status.setWordWrap(True)
    lay.addWidget(status)

    def do_install() -> None:
        try:
            def progress(done: int, total: int) -> None:
                if total:
                    bar.setValue(int(done * 100 / total))
                    status.setText(f"正在释放内置安装包 / Extracting: {done} / {total} 项")
            btn_install.setEnabled(False)
            dest = install(Path(row_path.text().strip()), net.isChecked(), progress=progress)
            bar.setValue(100)
            status.setText("安装完成。")
            QMessageBox.information(win, "完成", f"已安装到：\n{dest}\n\n卸载：运行该目录下的 卸载.bat")
            win.close()
        except Exception as e:
            btn_install.setEnabled(True)
            QMessageBox.critical(win, "安装失败", f"{e}")

    btn_install = QPushButton("安装 / Install")
    btn_install.clicked.connect(do_install)
    lay.addWidget(btn_install)
    win.show()
    app.exec()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--silent", action="store_true", help="install without GUI")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--target", type=Path)
    ap.add_argument("--disable-network", action="store_true")
    args = ap.parse_args()
    if args.silent or args.uninstall:
        if not args.target:
            ap.error("--target is required with --silent / --uninstall")
        try:
            if args.uninstall:
                uninstall(args.target)
                print("UNINSTALL OK")
            else:
                print("INSTALL OK ->", install(args.target, args.disable_network))
        except Exception as e:
            print("ERROR:", e, file=sys.stderr)
            return 1
        return 0
    run_gui()
    return 0


if __name__ == "__main__":
    sys.exit(main())
