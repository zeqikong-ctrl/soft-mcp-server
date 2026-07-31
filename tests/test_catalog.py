# -*- coding: utf-8 -*-
"""soft-mcp-server 计算正确性校验。

核心不变量：compute_soft_budget 必须严格按目录单价累加、再 × 风格系数，
不得出现硬编码或漂移。测试直接读取同一份 config/soft_catalog.json 自算
expected，与函数输出逐项比对。
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.catalog import soft_prices as cat  # noqa: E402

CATALOG = cat.load_catalog()
PRICES = CATALOG["prices"]
ZONES = CATALOG["zones"]
ROOM_TO_ZONES = CATALOG["room_to_zones"]
ZONE_TO_ROOM = CATALOG["zone_to_room"]
STYLE_MULT = CATALOG["style_mult"]


def _price_for(space: str, item: str, tier: str) -> int:
    for p in PRICES:
        if p["space"] == space and p["item"] == item:
            return p["prices"][tier]
    raise KeyError(f"{space}/{item}")


def _expected(style: str, rooms, tier: str) -> dict:
    """独立按目录重算 expected，避免与实现共用代码路径。"""
    zones = set()
    if rooms:
        for r in rooms:
            zones.update(ROOM_TO_ZONES.get(r, []))
        zones.add("全屋通用")
    else:
        zones.update(ZONES)
    by_room = []
    subtotal = 0
    for zone in ZONES:
        if zone not in zones:
            continue
        items = [p for p in PRICES if p["space"] == zone]
        room_items = [{"item": it["item"], "unit": it["unit"],
                       "price": it["prices"][tier], "note": it.get("note", "")}
                      for it in items]
        room_sub = sum(x["price"] for x in room_items)
        subtotal += room_sub
        by_room.append({"room": ZONE_TO_ROOM.get(zone, zone),
                        "items": room_items, "subtotal": room_sub})
    mult = STYLE_MULT[style]
    return {"subtotal": subtotal, "total": round(subtotal * mult), "by_room": by_room}


def test_catalog_has_54_items():
    assert len(PRICES) == 54, f"期望 54 项软装，实际 {len(PRICES)}"


def test_zones_order_and_full_house():
    # 全屋满配（rooms=None）应覆盖全部 8 区域
    r = cat.compute_soft_budget("奶油", None, "标准")
    room_names = {b["room"] for b in r["by_room"]}
    assert room_names == set(ZONE_TO_ROOM.values()), room_names
    # 自算核对
    exp = _expected("奶油", None, "标准")
    assert r["subtotal"] == exp["subtotal"]
    assert r["total"] == exp["total"]


def test_style_mult_applied():
    # 同档位、不同风格：total 应严格按比例
    base = cat.compute_soft_budget("奶油", ["客厅"], "标准")["subtotal"]
    fr = cat.compute_soft_budget("法式", ["客厅"], "标准")
    ms = cat.compute_soft_budget("现代简约", ["客厅"], "标准")
    assert fr["total"] == round(base * STYLE_MULT["法式"])
    assert ms["total"] == round(base * STYLE_MULT["现代简约"])
    assert fr["style_mult"] == STYLE_MULT["法式"]
    assert ms["style_mult"] == STYLE_MULT["现代简约"]


def test_tier_switch_changes_total():
    cheap = cat.compute_soft_budget("新中式", ["主卧"], "最简")
    lux = cat.compute_soft_budget("新中式", ["主卧"], "轻奢")
    assert lux["total"] > cheap["total"]
    assert cheap["tier_source"] == "经济型"
    assert lux["tier_source"] == "高端"
    # 主卧床(1.8m)：最简 2500 vs 轻奢 15000
    assert _price_for("主卧", "床(1.8m)", "最简") == 2500
    assert _price_for("主卧", "床(1.8m)", "轻奢") == 15000


def test_kitchen_bathroom_have_no_soft_items():
    # 厨房/卫生间在目录中无软装项，不应出现在 by_room
    r = cat.compute_soft_budget("奶油", ["厨房", "卫生间", "阳台"], "标准")
    room_names = {b["room"] for b in r["by_room"]}
    assert "厨房" not in room_names
    assert "卫生间" not in room_names
    assert "阳台" in room_names


def test_by_room_items_match_catalog():
    r = cat.compute_soft_budget("现代简约", ["客厅", "餐厅"], "标准")
    # 逐项核对单价与目录一致
    for block in r["by_room"]:
        zone = None
        for z, name in ZONE_TO_ROOM.items():
            if name == block["room"]:
                zone = z
                break
        for it in block["items"]:
            assert it["price"] == _price_for(zone, it["item"], "标准")
