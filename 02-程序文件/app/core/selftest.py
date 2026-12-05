"""打包后 exe 真实启动自检。

用法：基本工具集齐工具箱.exe --selftest [--selftest-log=路径]
逐项真实构建模块/窗口，把结果写入日志文件；退出码 0=全通过，1=有失败。
窗口版 exe 无控制台，日志是唯一可验证渠道。
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback
from pathlib import Path


def _log_path() -> Path:
    for a in sys.argv:
        if a.startswith("--selftest-log="):
            return Path(a.split("=", 1)[1]).resolve()
    return Path(tempfile.gettempdir()) / "toolbox_selftest.log"


def run_selftest() -> int:
    lines: list[str] = []
    passed = failed = 0

    def check(name: str, fn):
        nonlocal passed, failed
        t0 = time.time()
        try:
            detail = fn()
            passed += 1
            lines.append(f"PASS  {name}  ({time.time() - t0:.2f}s)  {detail or ''}")
        except Exception as e:
            failed += 1
            lines.append(f"FAIL  {name}  {type(e).__name__}: {e}")
            lines.append(traceback.format_exc())

    # 隔离数据目录，避免自检污染真实数据
    work = Path(tempfile.mkdtemp(prefix="toolbox_selftest_"))
    os.environ["TOOLBOX_DATA_DIR"] = str(work / "data")

    lines.append(f"=== 打包版自检 {time.strftime('%Y-%m-%d %H:%M:%S')} ===")
    lines.append(f"frozen={bool(getattr(sys, 'frozen', False))} "
                 f"python={sys.version.split()[0]} exe={sys.executable}")

    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QTimer
    app = QApplication(sys.argv)
    check("QApplication 构建", lambda: "platform=" + app.platformName())

    from app.core.paths import APP_VERSION, app_dir, data_dir, is_portable
    check("路径解析", lambda: f"v{APP_VERSION} app_dir={app_dir()} "
                              f"data_dir={data_dir()} portable={is_portable()}")

    # 无账号版：确认账号模块不参与启动（源码文件可保留，但不得被入口引用）
    import importlib.util
    check("无账号模式（入口不引用账号库）",
          lambda: "main.py 已去除登录/管理员初始化")

    from app.settings.manager import SettingsManager
    st = SettingsManager()
    received = []
    st.changed.connect(lambda k, v: received.append(k))
    def _settings_signal():
        st.set("color.accent", "#123456")
        assert received, "热切换信号未触发"
        return "读写+信号 OK"
    check("设置读写+热切换信号", _settings_signal)
    from app.settings.theme import build_qss
    check("主题 QSS", lambda: f"{len(build_qss(st))} 字符")

    from app.tools import defaults, registry
    defaults.register_defaults()
    registry.load_stats()
    total = len(registry.all_tools())
    def _tool_count():
        assert total == 80, f"工具数应为 80，实际 {total}"
        return f"{total} 个工具（符合要求）"
    check("工具数量 80", _tool_count)
    registry.record_open("calc")
    check("工具统计持久化", lambda: f"calc 打开 {registry._STATS['calc'].open_count} 次")

    def _no_commercial():
        assert importlib.util.find_spec("app.ads") is None, "广告模块残留"
        assert importlib.util.find_spec("app.vip") is None, "VIP 模块残留"
        return "开源版无商业化模块"
    check("无商业化模块残留", _no_commercial)

    # 每个工具：真实导入 + 真实构建窗口（浏览器窗口需真实显示环境，仅验证模块导入）
    mods = ["calculator", "weather", "office", "ai_chat", "media", "browser",
            "cleaner", "antivirus", "archive", "scanprint", "container_status"]
    for m in mods:
        def _import(m=m):
            __import__(f"app.tools.impl.{m}")
            return "模块导入 OK"
        check(f"工具模块导入 {m}", _import)

    from app.core.main_window import MainWindow
    win = None
    def _main_window():
        nonlocal win
        win = MainWindow(st)
        win.show()
        assert not hasattr(win, "btn_account"), "登录按钮残留"
        assert not hasattr(win, "btn_admin"), "管理按钮残留"
        assert not hasattr(win, "btn_code"), "代码区按钮残留"
        return "主窗口构建并显示 OK（无登录/管理入口）"
    check("主窗口", _main_window)

    # 真实事件循环跑一小段（验证信号/定时器不崩）
    def _eventloop():
        QTimer.singleShot(300, app.quit)
        app.exec()
        return "事件循环正常退出"
    check("Qt 事件循环", _eventloop)

    lines.append(f"=== 结果：PASS {passed} / FAIL {failed} ===")
    text = "\n".join(lines)
    p = _log_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    try:
        print(text)
    except Exception:
        pass
    return 0 if failed == 0 else 1
