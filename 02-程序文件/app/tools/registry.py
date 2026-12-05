"""工具注册表：插件式注册 + 分类查询 + 使用统计（本地 JSON，无账号）。"""
from __future__ import annotations

import json
from collections import defaultdict
from typing import Dict, List, Optional

from app.core.plugin import ToolInfo, ToolUseStat
from app.core.paths import stats_json_path

_TOOLS: Dict[str, ToolInfo] = {}
_STATS: Dict[str, ToolUseStat] = {}


def _save_stats() -> None:
    p = stats_json_path()
    data = {tid: {"open_count": s.open_count, "total_seconds": s.total_seconds}
            for tid, s in _STATS.items()}
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def register(tool: ToolInfo) -> None:
    _TOOLS[tool.id] = tool
    _STATS.setdefault(tool.id, ToolUseStat(tool.id))


def all_tools() -> List[ToolInfo]:
    return list(_TOOLS.values())


def get(tool_id: str) -> Optional[ToolInfo]:
    return _TOOLS.get(tool_id)


def categories() -> List[str]:
    seen, order = set(), []
    for t in _TOOLS.values():
        if t.category not in seen:
            seen.add(t.category)
            order.append(t.category)
    return order


def tools_by_usage() -> Dict[str, List[ToolInfo]]:
    """按用途分类（默认模式）。"""
    grouped: Dict[str, List[ToolInfo]] = defaultdict(list)
    for t in _TOOLS.values():
        grouped[t.category].append(t)
    return dict(grouped)


def tools_by_frequency() -> Dict[str, List[ToolInfo]]:
    """按使用频率分类：常用（score 前 1/3）/ 较少 / 待发现。"""
    ranked = sorted(_TOOLS.values(), key=lambda t: -_STATS.get(t.id, ToolUseStat(t.id)).score)
    n = max(len(ranked), 1)
    cut1, cut2 = max(1, n // 3), max(2, 2 * n // 3)
    groups: Dict[str, List[ToolInfo]] = defaultdict(list)
    for i, t in enumerate(ranked):
        if i < cut1:
            groups["常用"].append(t)
        elif i < cut2:
            groups["较少使用"].append(t)
        else:
            groups["待发现"].append(t)
    return dict(groups)


def load_stats() -> None:
    p = stats_json_path()
    if not p.is_file():
        return
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return
    for tool_id, item in data.items():
        st = _STATS.setdefault(tool_id, ToolUseStat(tool_id))
        st.open_count = int(item.get("open_count", 0))
        st.total_seconds = int(item.get("total_seconds", 0))


def record_open(tool_id: str) -> None:
    st = _STATS.setdefault(tool_id, ToolUseStat(tool_id))
    st.open_count += 1
    _save_stats()


def record_seconds(tool_id: str, seconds: int) -> None:
    st = _STATS.setdefault(tool_id, ToolUseStat(tool_id))
    st.total_seconds += int(seconds)
    _save_stats()
