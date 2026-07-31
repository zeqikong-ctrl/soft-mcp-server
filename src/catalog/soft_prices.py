# -*- coding: utf-8 -*-
"""软装预算目录（唯一数据源）+ 确定性预算计算。

数据来自 config/soft_catalog.json（用户《软装报价清单》通用模板，P3 从
interior-ai-agent 内嵌 SOFT_PRICES 抽出，仅在本仓库持有）。

设计原则（对齐 quote-mcp-server）：
- 本模块只做确定性计算，不依赖 LLM、不调用外部服务。
- 返回结构与历史 interior-ai-agent 的 generate_soft_budget 完全一致，
  编排层改为经 MCP 调用本模块即可无缝替换，前端无需改动。

返回结构：{style, tier, tier_source, style_mult, by_room, subtotal, total, note}
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
CATALOG_PATH = ROOT / "config" / "soft_catalog.json"

# 模块级缓存，避免每次请求重读磁盘
_CATALOG: Optional[Dict[str, Any]] = None

STYLES = ["奶油", "中古", "现代简约", "新中式", "法式"]
TIERS = ("最简", "标准", "轻奢")


def load_catalog() -> Dict[str, Any]:
    """读取并缓存软装目录（全量：zones / 映射 / 风格系数 / 54 项单价）。"""
    global _CATALOG
    if _CATALOG is None:
        _CATALOG = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    return _CATALOG


def get_catalog() -> Dict[str, Any]:
    """返回全量软装目录（供 soft_catalog MCP 工具透出给 Host）。"""
    return load_catalog()


def _normalize_style(style: str) -> str:
    if style not in STYLES:
        return "现代简约"
    return style


def _normalize_tier(tier: str) -> str:
    if tier not in TIERS:
        return "标准"
    return tier


def compute_soft_budget(
    style: str,
    rooms: Optional[List[str]] = None,
    tier: str = "标准",
) -> Dict[str, Any]:
    """生成同风格软装预算估算（确定性，基于目录单价表）。

    逻辑：按房间过滤报价区域 → 取对应档单价累加（通用基准价）→ × 风格系数。
    返回结构与旧 generate_soft_budget 完全一致：
        {style, tier, tier_source, style_mult, by_room, subtotal, total, note}

    rooms 为 None / 空 → 计算全部 8 个区域（全屋满配）。
    编排层（interior-ai-agent）会在调用前用 soft_taxonomy 把 None 解析成
    具体房间列表，因此这里不依赖任何编排层文件。
    """
    cat = load_catalog()
    style = _normalize_style(style)
    tier = _normalize_tier(tier)

    room_to_zones = cat.get("room_to_zones", {})
    zone_to_room = cat.get("zone_to_room", {})
    zones_order = cat.get("zones", [])
    prices = cat.get("prices", [])
    style_mult = cat.get("style_mult", {})
    tier_source = cat.get("tier_source", {})

    # 收集报价区域：显式房间映射 + 全屋通用；rooms 为 None/空 → 全屋满配（8 区域）
    zones: set = set()
    if rooms:
        for r in rooms:
            if r:
                zones.update(room_to_zones.get(r, []))
        zones.add("全屋通用")
    else:
        zones.update(zones_order)

    by_room: List[Dict[str, Any]] = []
    subtotal = 0
    for zone in zones_order:
        if zone not in zones:
            continue
        items = [p for p in prices if p["space"] == zone]
        room_items = [
            {
                "item": it["item"],
                "unit": it["unit"],
                "price": it["prices"][tier],
                "note": it.get("note", ""),
            }
            for it in items
        ]
        room_sub = sum(x["price"] for x in room_items)
        subtotal += room_sub
        by_room.append({
            "room": zone_to_room.get(zone, zone),
            "items": room_items,
            "subtotal": room_sub,
        })

    mult = float(style_mult.get(style, 1.0))
    total = round(subtotal * mult)
    return {
        "style": style,
        "tier": tier,
        "tier_source": tier_source.get(tier, tier),
        "style_mult": mult,
        "by_room": by_room,
        "subtotal": subtotal,
        "total": total,
        "note": "参考非合同价；按通用基准价（不分风格）累加后 × 风格系数估算，随市场/品牌/选购数量浮动。",
    }
