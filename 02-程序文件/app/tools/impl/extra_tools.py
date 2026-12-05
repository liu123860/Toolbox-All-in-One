"""扩充工具实现（30 个）：生活 / 办公 / 文本 / 编码 / 系统小工具。

每个工厂返回可直接使用的 QWidget；不依赖第三方库，仅用 Qt + 标准库。
"""
from __future__ import annotations

import hashlib
import os
import random
import re
import string
import sys
import time
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDateEdit, QFileDialog, QFormLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QSpinBox, QDoubleSpinBox, QVBoxLayout, QWidget,
)


# ---------------------------------------------------------------- 通用构建器
def _shell(title: str, desc: str):
    w = QWidget()
    w.setWindowTitle(f"{title} · 基本工具集齐工具箱")
    w.resize(620, 460)
    lay = QVBoxLayout(w)
    h = QLabel(desc)
    h.setObjectName("subtle")
    h.setWordWrap(True)
    lay.addWidget(h)
    return w, lay


def _transform(title: str, desc: str, fn, placeholder="在此输入文本…"):
    """输入文本 → 点击处理 → 输出结果。"""
    w, lay = _shell(title, desc)
    inp = QPlainTextEdit()
    inp.setPlaceholderText(placeholder)
    lay.addWidget(inp, stretch=1)
    out = QPlainTextEdit()
    out.setReadOnly(True)
    out.setPlaceholderText("处理结果")
    lay.addWidget(out, stretch=1)
    btn = QPushButton("处理 / Process")
    def run():
        try:
            out.setPlainText(fn(inp.toPlainText()))
        except Exception as e:
            out.setPlainText(f"错误：{e}")
    btn.clicked.connect(run)
    lay.addWidget(btn)
    return w


def _form(title: str, desc: str, fields, compute):
    """多字段表单 → 计算 → 结果显示。fields: [(label, widget)]"""
    w, lay = _shell(title, desc)
    form = QFormLayout()
    for label, widget in fields:
        form.addRow(label, widget)
    lay.addLayout(form)
    result = QLabel("结果将显示在这里")
    result.setObjectName("subtle")
    result.setWordWrap(True)
    lay.addWidget(result)
    btn = QPushButton("计算 / Compute")
    def run():
        try:
            result.setText(str(compute(fields)))
        except Exception as e:
            result.setText(f"错误：{e}")
    btn.clicked.connect(run)
    lay.addStretch(1)
    return w


# ---------------------------------------------------------------- 生活
def create_discount_widget():
    def calc(f):
        price = f[0][1].value(); off = f[1][1].value()
        pay = price * off / 10.0
        return f"{off} 折 → 到手 ¥{pay:.2f}，省 ¥{price - pay:.2f}"
    price = QDoubleSpinBox(); price.setRange(0, 10_000_000); price.setValue(100)
    off = QDoubleSpinBox(); off.setRange(0, 10); off.setValue(8); off.setSuffix(" 折")
    return _form("折扣计算", "原价 × 折扣，算出到手价与省钱金额。",
                 [("原价（元）", price), ("折扣", off)], calc)


def create_interest_widget():
    def calc(f):
        p = f[0][1].value(); r = f[1][1].value(); y = f[2][1].value()
        simple = p * r / 100 * y
        compound = p * (1 + r / 100) ** y - p
        return f"单利 ¥{simple:.2f}｜复利 ¥{compound:.2f}（年利率 {r}%，{y} 年）"
    p = QDoubleSpinBox(); p.setRange(0, 1e9); p.setValue(10000)
    r = QDoubleSpinBox(); r.setRange(0, 100); r.setValue(3)
    y = QSpinBox(); y.setRange(1, 100); y.setValue(1)
    return _form("利息计算", "本金、年利率、年数，算单利与复利。",
                 [("本金（元）", p), ("年利率（%）", r), ("年数", y)], calc)


def create_age_widget():
    def calc(f):
        d = f[0][1].date().toPython()
        today = date.today()
        years = today.year - d.year - ((today.month, today.day) < (d.month, d.day))
        days = (today - d).days
        return f"已出生 {days} 天，约 {years} 岁零 {(today - date(today.year - years if today.month >= d.month else today.year - years - 1, d.month, d.day)).days} 天"
    de = QDateEdit(); de.setCalendarPopup(True); de.setDisplayFormat("yyyy-MM-dd")
    de.setDate(datetime(1995, 1, 1))
    return _form("年龄计算", "输入出生日期，算精确年龄与天数。", [("出生日期", de)], calc)


def create_idcard_widget():
    def check(text):
        s = text.strip().upper()
        if len(s) != 18:
            return "长度不是 18 位"
        if not s[:17].isdigit():
            return "前 17 位必须是数字"
        weights = [7,9,10,5,8,4,2,1,6,3,7,9,10,5,8,4,2]
        codes = "10X98765432"
        total = sum(int(s[i]) * weights[i] for i in range(17))
        expect = codes[total % 11]
        ok = s[17] == expect
        birth = s[6:14]
        return f"校验位={'正确' if ok else '错误（应为 '+expect+'）'}｜出生码 {birth}｜{'格式有效' if ok else '无效'}"
    return _transform("身份证校验", "18 位身份证号校验位验证（仅本地算法，不联网、不留存）。",
                      check, "输入 18 位身份证号…")


def create_lottery_widget():
    w, lay = _shell("随机选号", "双色球 / 大乐透随机号码，仅供娱乐。")
    combo = QComboBox(); combo.addItems(["双色球 6+1", "大乐透 5+2"])
    lay.addWidget(combo)
    out = QLabel("点击生成")
    out.setObjectName("subtle"); out.setWordWrap(True)
    btn = QPushButton("生成 / Generate")
    def gen():
        if combo.currentIndex() == 0:
            reds = sorted(random.sample(range(1, 34), 6))
            blue = random.randint(1, 16)
            out.setText("红球 " + " ".join(f"{n:02d}" for n in reds) + f"  蓝球 {blue:02d}")
        else:
            fronts = sorted(random.sample(range(1, 36), 5))
            backs = sorted(random.sample(range(1, 13), 2))
            out.setText("前区 " + " ".join(f"{n:02d}" for n in fronts)
                        + "  后区 " + " ".join(f"{n:02d}" for n in backs))
    btn.clicked.connect(gen)
    lay.addWidget(btn); lay.addWidget(out); lay.addStretch(1)
    return w


def create_exchange_widget():
    # 固定参考汇率（1 单位外币 ≈ 人民币），离线参考，非实时
    rates = {"美元 USD": 7.10, "欧元 EUR": 7.75, "日元 JPY": 0.048,
             "港币 HKD": 0.91, "英镑 GBP": 9.05, "韩元 KRW": 0.0053}
    def calc(f):
        c = f[0][1].currentText(); amount = f[1][1].value()
        r = rates[c]
        return f"{amount} {c.split()[1]} ≈ ¥{amount * r:.2f}（离线参考汇率，非实时）"
    combo = QComboBox(); combo.addItems(list(rates))
    amount = QDoubleSpinBox(); amount.setRange(0, 1e9); amount.setValue(100)
    return _form("汇率换算", "离线参考汇率换算（非实时，请以银行牌价为准）。",
                 [("币种", combo), ("金额", amount)], calc)


def create_countdown_widget():
    def calc(f):
        target = f[0][1].date().toPython()
        days = (target - date.today()).days
        return f"距离 {target.isoformat()} 还有 {days} 天" if days >= 0 else f"已过去 {-days} 天"
    de = QDateEdit(); de.setCalendarPopup(True); de.setDisplayFormat("yyyy-MM-dd")
    de.setDate(date.today() + timedelta(days=30))
    return _form("日期倒计时", "算距离某个日期还有多少天。", [("目标日期", de)], calc)


def create_workday_widget():
    def calc(f):
        y = f[0][1].value(); m = f[1][1].value()
        d = date(y, m, 1)
        workdays = 0
        while d.month == m:
            if d.weekday() < 5:
                workdays += 1
            d += timedelta(days=1)
        return f"{y} 年 {m} 月共 {workdays} 个工作日"
    y = QSpinBox(); y.setRange(2000, 2100); y.setValue(date.today().year)
    m = QSpinBox(); m.setRange(1, 12); m.setValue(date.today().month)
    return _form("工作日统计", "统计某年某月的工作日天数（周一至周五）。",
                 [("年份", y), ("月份", m)], calc)


def create_ip_widget():
    w, lay = _shell("IP 地址校验", "校验 IPv4 地址格式，拆解网段信息。")
    inp = QLineEdit(); inp.setPlaceholderText("例如 192.168.1.1")
    lay.addWidget(inp)
    out = QLabel("结果将显示在这里"); out.setWordWrap(True); out.setObjectName("subtle")
    def run():
        s = inp.text().strip()
        parts = s.split(".")
        if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
            out.setText("无效 IPv4 地址")
            return
        cls = "A" if int(parts[0]) < 128 else "B" if int(parts[0]) < 192 else "C"
        private = (parts[0] == "10" or (parts[0] == "192" and parts[1] == "168")
                   or (parts[0] == "172" and 16 <= int(parts[1]) <= 31))
        out.setText(f"有效 IPv4｜{cls} 类｜{'内网地址' if private else '公网地址'}｜网段 {'.'.join(parts[:3])}.0/24")
    btn = QPushButton("校验 / Check"); btn.clicked.connect(run)
    lay.addWidget(btn); lay.addWidget(out); lay.addStretch(1)
    return w


# ---------------------------------------------------------------- 文本办公
def create_text_dedup_widget():
    def dedup(text):
        lines = [l for l in text.splitlines()]
        seen, out = set(), []
        for l in lines:
            if l not in seen:
                seen.add(l); out.append(l)
        return "\n".join(out) + f"\n\n[去重 {len(lines) - len(out)} 行]"
    return _transform("文本去重", "按行去重，保留首次出现顺序。", dedup)


def create_text_sort_widget():
    def sort_text(text):
        lines = text.splitlines()
        return "\n".join(sorted(lines, key=lambda s: (s.lower(), s)))
    return _transform("文本排序", "按行升序排序（不区分大小写优先）。", sort_text)


def create_text_replace_widget():
    w, lay = _shell("批量替换", "在文本中批量替换指定内容。")
    old = QLineEdit(); old.setPlaceholderText("要替换的内容")
    new = QLineEdit(); new.setPlaceholderText("替换为")
    form = QFormLayout(); form.addRow("查找", old); form.addRow("替换为", new)
    lay.addLayout(form)
    text = QPlainTextEdit(); text.setPlaceholderText("文本内容")
    lay.addWidget(text, stretch=1)
    out = QPlainTextEdit(); out.setReadOnly(True)
    lay.addWidget(out, stretch=1)
    def run():
        o = old.text()
        if not o:
            out.setPlainText("请先填写要替换的内容")
            return
        out.setPlainText(text.toPlainText().replace(o, new.text()))
    btn = QPushButton("替换 / Replace"); btn.clicked.connect(run)
    lay.addWidget(btn)
    return w


def create_line_number_widget():
    def add_num(text):
        lines = text.splitlines()
        return "\n".join(f"{i:>3}. {l}" for i, l in enumerate(lines, 1))
    return _transform("行号工具", "给每一行加上行号。", add_num)


def create_cn_number_widget():
    def to_cn(text):
        try:
            n = int(text.strip())
        except ValueError:
            return "请输入整数"
        neg = "负" if n < 0 else ""
        n = abs(n)
        digits = "零一二三四五六七八九"
        units = ["", "十", "百", "千", "万", "十万", "百万", "千万", "亿"]
        if n == 0:
            return "零"
        s = str(n)
        out = ""
        for i, ch in enumerate(s):
            d = int(ch); pos = len(s) - i - 1
            if d == 0:
                if out and not out.endswith("零"):
                    out += "零"
            else:
                out += digits[d] + units[pos]
        return neg + out.rstrip("零")
    return _transform("数字转中文", "把整数转成中文读法（如 12345 → 一万二千三百四十五）。",
                      to_cn, "输入整数…")


def create_word_freq_widget():
    def freq(text):
        words = re.findall(r"[A-Za-z]+|[\u4e00-\u9fff]+", text.lower())
        from collections import Counter
        c = Counter(words)
        return "\n".join(f"{w}\t{n}" for w, n in c.most_common(50))
    return _transform("词频统计", "统计英文单词与中文词块出现次数（Top 50）。", freq)


def create_text_stats_widget():
    def stats(text):
        chars = len(text)
        no_space = len(re.sub(r"\s", "", text))
        lines = len(text.splitlines())
        words = len(re.findall(r"\S+", text))
        cn = len(re.findall(r"[\u4e00-\u9fff]", text))
        return f"字符 {chars}｜不含空白 {no_space}｜行 {lines}｜词 {words}｜汉字 {cn}"
    return _transform("文本统计", "字符数、行数、词数、汉字数一次统计。", stats)


def create_string_reverse_widget():
    def rev(text):
        return "\n".join(line[::-1] for line in text.splitlines())
    return _transform("文本反转", "逐行反转字符顺序。", rev)


# ---------------------------------------------------------------- 编码
def create_md5_widget():
    def md5(text):
        b = text.encode("utf-8")
        return (f"MD5    {hashlib.md5(b).hexdigest()}\n"
                f"SHA1   {hashlib.sha1(b).hexdigest()}\n"
                f"SHA256 {hashlib.sha256(b).hexdigest()}")
    return _transform("文本哈希", "对文本计算 MD5 / SHA1 / SHA256。", md5)


def create_uuid_widget():
    w, lay = _shell("UUID 生成", "批量生成 UUID v4。")
    spin = QSpinBox(); spin.setRange(1, 100); spin.setValue(10)
    form = QFormLayout(); form.addRow("生成数量", spin); lay.addLayout(form)
    out = QPlainTextEdit(); out.setReadOnly(True); lay.addWidget(out, stretch=1)
    def gen():
        out.setPlainText("\n".join(str(uuid.uuid4()) for _ in range(spin.value())))
    btn = QPushButton("生成 / Generate"); btn.clicked.connect(gen)
    lay.addWidget(btn); gen()
    return w


def create_case_random_widget():
    def mix(text):
        return "".join(c.upper() if random.random() < 0.5 else c.lower() for c in text)
    return _transform("随机大小写", "把文本的每个字母随机转成大小写。", mix)


def create_alnum_widget():
    def gen(text):
        try:
            n = int(text.strip())
        except ValueError:
            return "请输入长度数字"
        if n < 1 or n > 200:
            return "长度需在 1-200 之间"
        chars = string.ascii_letters + string.digits
        return "".join(random.SystemRandom().choice(chars) for _ in range(n))
    return _transform("随机字符串", "生成指定长度的随机字母数字串。", gen, "输入长度，如 16")


def create_color_hex_widget():
    def conv(text):
        m = re.match(r"^#?([0-9a-fA-F]{6})$", text.strip())
        if m:
            h = m.group(1)
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            return f"RGB ({r}, {g}, {b})\nHSV 约 {_rgb_to_hsv(r, g, b)}"
        m = re.match(r"^\s*(\d{1,3})\s*[,，]\s*(\d{1,3})\s*[,，]\s*(\d{1,3})\s*$", text)
        if m:
            r, g, b = (int(x) for x in m.groups())
            if max(r, g, b) > 255:
                return "RGB 值需在 0-255 之间"
            return f"#{r:02X}{g:02X}{b:02X}\nHSV 约 {_rgb_to_hsv(r, g, b)}"
        return "支持 #RRGGBB 或 R,G,B"
    def _rgb_to_hsv(r, g, b):
        import colorsys
        h, s, v = colorsys.rgb_to_hsv(r/255, g/255, b/255)
        return f"({int(h*360)}°, {int(s*100)}%, {int(v*100)}%)"
    return _transform("颜色换算", "HEX ↔ RGB 互转，附 HSV 参考值。", conv, "#2E7CF6 或 46,124,246")


# ---------------------------------------------------------------- 系统
def create_env_widget():
    def filt(text):
        kw = text.strip().lower()
        items = sorted(os.environ.items())
        if kw:
            items = [(k, v) for k, v in items if kw in k.lower()]
        return "\n".join(f"{k}={v}" for k, v in items[:300])
    return _transform("环境变量", "查看/搜索当前用户环境变量（只读）。", filt, "输入关键字过滤，留空显示全部")


def create_path_widget():
    def show(_):
        return "\n".join(f"{i+1}. {p}" for i, p in enumerate(sys.path))
    return _transform("Python 路径", "查看当前解释器的模块搜索路径（只读）。", show, "点击处理显示")


def create_dir_tree_widget():
    w, lay = _shell("目录树", "生成一个目录的树状结构（只读，不修改文件）。")
    path = QLineEdit(); path.setPlaceholderText("目录路径")
    lay.addWidget(path)
    row = QPushButton("浏览…")
    def browse():
        d = QFileDialog.getExistingDirectory(w, "选择目录")
        if d:
            path.setText(d)
    row.clicked.connect(browse)
    lay.addWidget(row)
    out = QPlainTextEdit(); out.setReadOnly(True); lay.addWidget(out, stretch=1)
    def run():
        root = Path(path.text().strip())
        if not root.is_dir():
            out.setPlainText("目录不存在")
            return
        lines = []
        for r, dirs, files in os.walk(root):
            depth = Path(r).relative_to(root).parts
            indent = "    " * len(depth)
            lines.append(indent + Path(r).name)
            for f in files[:30]:
                lines.append(indent + "  ├ " + f)
            if len(lines) > 500:
                lines.append("… 已截断（最多 500 行）")
                break
        out.setPlainText("\n".join(lines))
    btn = QPushButton("生成 / Generate"); btn.clicked.connect(run)
    lay.addWidget(btn)
    return w


def create_timestamp_now_widget():
    w, lay = _shell("当前时间", "查看当前时间戳与多种格式。")
    out = QPlainTextEdit(); out.setReadOnly(True); lay.addWidget(out, stretch=1)
    def refresh():
        now = datetime.now()
        ts = time.time()
        out.setPlainText(
            f"本地时间   {now:%Y-%m-%d %H:%M:%S}\n"
            f"UTC 时间   {datetime.utcnow():%Y-%m-%d %H:%M:%S}\n"
            f"秒级时间戳 {int(ts)}\n"
            f"毫秒时间戳 {int(ts*1000)}\n"
            f"ISO 8601   {now.isoformat()}\n"
            f"星期       {['一','二','三','四','五','六','日'][now.weekday()]}")
    btn = QPushButton("刷新 / Refresh"); btn.clicked.connect(refresh)
    lay.addWidget(btn); refresh()
    return w


def create_hash_check_widget():
    def check(text):
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        if len(lines) != 2:
            return "第一行：原文；第二行：MD5 哈希"
        expect = lines[1].lower()
        actual = hashlib.md5(lines[0].encode("utf-8")).hexdigest()
        return f"{'匹配 ✓' if actual == expect else '不匹配 ✗'}\n计算值 {actual}\n期望值 {expect}"
    return _transform("MD5 校验", "验证文本与其 MD5 是否匹配。", check, "第一行原文\n第二行MD5")


def create_base_len_widget():
    def conv(text):
        b = text.encode("utf-8")
        return f"字符数 {len(text)}｜UTF-8 字节 {len(b)}｜Unicode 码点 {len(text)}"
    return _transform("字节长度", "查看文本的字符数与 UTF-8 字节数。", conv)


def create_gcd_widget():
    def calc(f):
        a, b = f[0][1].value(), f[1][1].value()
        import math
        return f"最大公约数 {math.gcd(a, b)}｜最小公倍数 {abs(a*b)//math.gcd(a, b) if a and b else 0}"
    a = QSpinBox(); a.setRange(-10**9, 10**9); a.setValue(12)
    b = QSpinBox(); b.setRange(-10**9, 10**9); b.setValue(18)
    return _form("公约数公倍数", "计算两个整数的最大公约数与最小公倍数。",
                 [("整数 A", a), ("整数 B", b)], calc)


def create_prime_widget():
    def check(text):
        try:
            n = int(text.strip())
        except ValueError:
            return "请输入整数"
        if n < 2:
            return f"{n} 不是质数"
        i = 2
        while i * i <= n:
            if n % i == 0:
                return f"{n} 不是质数（可被 {i} 整除）"
            i += 1
        return f"{n} 是质数"
    return _transform("质数判断", "判断一个整数是否为质数。", check, "输入整数…")


def create_percent_widget():
    def calc(f):
        cur = f[0][1].value(); base = f[1][1].value()
        if base == 0:
            return "基数不能为 0"
        diff = cur - base
        return f"变化 {diff:+.2f}｜占比 {cur/base*100:.2f}%｜增幅 {diff/base*100:+.2f}%"
    cur = QDoubleSpinBox(); cur.setRange(-1e9, 1e9); cur.setValue(120)
    base = QDoubleSpinBox(); base.setRange(-1e9, 1e9); base.setValue(100)
    return _form("百分比计算", "算占比、增减额与增幅。",
                 [("当前值", cur), ("基准值", base)], calc)
