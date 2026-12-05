"""基本工具集齐·免下载工具箱（开源版）— 程序入口。

无账号版：启动直接进入主窗口，无登录/注册/管理员。
便携版：--portable 或程序目录 portable.marker → 数据存程序目录、省资源。
数据：设置与工具使用统计均为本地 JSON，不含任何账号信息。
"""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app.core.main_window import MainWindow
from app.core.paths import APP_NAME, APP_VERSION, is_portable
from app.settings.manager import SettingsManager
from app.settings.theme import build_qss
from app.tools import defaults, registry


def main() -> int:
    # 打包后真实启动自检
    if "--selftest" in sys.argv:
        from app.core.selftest import run_selftest
        return run_selftest()

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)

    # 应用窗口图标（打包后随 _internal 一起分发）
    icon_path = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "toolbox.ico"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))

    settings = SettingsManager(portable=is_portable())

    # ---- 工具注册 + 使用统计（本地 JSON）
    defaults.register_defaults()
    registry.load_stats()

    # ---- 便携版：省资源策略（无广告概念）
    if is_portable():
        settings.set("speed.preload", "lazy")
        settings.set("effects.blur", False)
        settings.set("effects.transition", False)

    app.setStyleSheet(build_qss(settings))

    win = MainWindow(settings)
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
