#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""User-level download-and-install wizard (open-source edition).

Replaces the old tkinter-based setup. The old setup required a sibling
``Toolbox-All-in-One/`` folder that is NOT shipped on GitHub Releases, and
its GUI used ``tkinter`` which is absent from the CI Python. This version:
  * uses PySide6 for the GUI (the app already depends on PySide6);
  * downloads the portable zip from GitHub Releases at install time;
  * extracts it into the user-chosen directory with Zip-Slip protection;
  * keeps --silent / --uninstall / --target CLI compatibility;
  * installs a 卸载.bat that calls this exe with --uninstall.

No admin rights, no machine-wide registry writes, no services, no drivers.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

APP_NAME = "Toolbox-All-in-One"
MARKER = ".installed-by-setup"
FORBIDDEN = ("c:\\windows", "c:\\program files", "c:\\program files (x86)", "c:\\users\\default")
RELEASE_ZIP = ("https://github.com/liu123860/Toolbox-All-in-One/releases/latest/download/"
               "Toolbox-All-in-One-portable.zip")
RELEASES_PAGE = "https://github.com/liu123860/Toolbox-All-in-One/releases/latest"

PRIVACY_SHORT = (
    "隐私政策摘要 / Privacy\n\n"
    "本程序无广告、无付费、无遥测。账号与设置数据保存在本机 SQLite；\n"
    "密码仅存加盐哈希。安装过程仅联网下载官方发布包（GitHub Releases）。\n"
    "安装仅写入当前用户选择目录，不修改系统级配置。\n"
    "完整政策见安装目录下的 PRIVACY.md 与仓库 PRIVACY.md。\n\n"
    "No ads, no paid tiers, no telemetry. Data stays on this device.\n"
    "The installer only downloads the official release package from GitHub."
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


def _download(url: str, dest: Path, progress=None) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "Toolbox-Setup/2.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        total = int(resp.headers.get("Content-Length", 0))
        done = 0
        with dest.open("wb") as f:
            while True:
                chunk = resp.read(1024 * 512)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
    return dest


def install(target: Path, disable_network: bool = False, privacy_copy: Path | None = None,
            zip_path: Path | None = None, progress=None) -> Path:
    target = target.resolve()
    _guard(target)
    dest = target / APP_NAME
    if dest.exists():
        raise RuntimeError(f"target already exists: {dest}")

    target.mkdir(parents=True, exist_ok=True)
    tmpdir = Path(tempfile.mkdtemp(prefix="toolbox-setup-"))
    try:
        archive = zip_path
        if archive is None:
            archive = tmpdir / "portable.zip"
            _download(RELEASE_ZIP, archive, progress)
        with zipfile.ZipFile(archive) as zf:
            _safe_extract(zf, tmpdir / "payload")
        payload = tmpdir / "payload" / APP_NAME
        if not payload.is_dir():
            raise RuntimeError("archive does not contain the Toolbox-All-in-One payload folder")
        shutil.copytree(payload, dest)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    (dest / MARKER).write_text("created by setup_gui.py (download-install edition)\n", encoding="utf-8")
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
    win.setMinimumWidth(640)
    lay = QVBoxLayout(win)

    lay.addWidget(QLabel("基本工具集齐工具箱 · 开源版"))
    lay.addWidget(QLabel("安装仅写入您选择的目录，不需要管理员权限；不修改系统级配置。"))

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
    status = QLabel("准备安装。将从 GitHub Releases 下载官方发布包（约 238 MB）。")
    status.setWordWrap(True)
    lay.addWidget(status)

    def do_install() -> None:
        try:
            def progress(done: int, total: int) -> None:
                if total:
                    bar.setValue(int(done * 100 / total))
                    status.setText(f"下载中 / Downloading: {done // 1024 // 1024} / {total // 1024 // 1024} MB")
            btn_install.setEnabled(False)
            dest = install(Path(row_path.text().strip()), net.isChecked(), progress=progress)
            bar.setValue(100)
            status.setText("安装完成。")
            QMessageBox.information(win, "完成", f"已安装到：\n{dest}\n\n卸载：运行该目录下的 卸载.bat")
            win.close()
        except Exception as e:
            btn_install.setEnabled(True)
            QMessageBox.critical(
                win, "安装失败",
                f"{e}\n\n若在离线或网络受限环境，请手动下载发布包后重试：\n{RELEASES_PAGE}")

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
    ap.add_argument("--zip", type=Path, help="use a local zip instead of downloading")
    args = ap.parse_args()
    if args.silent or args.uninstall:
        if not args.target:
            ap.error("--target is required with --silent / --uninstall")
        try:
            if args.uninstall:
                uninstall(args.target)
                print("UNINSTALL OK")
            else:
                print("INSTALL OK ->", install(args.target, args.disable_network, zip_path=args.zip))
        except Exception as e:
            print("ERROR:", e, file=sys.stderr)
            return 1
        return 0
    run_gui()
    return 0


if __name__ == "__main__":
    sys.exit(main())
