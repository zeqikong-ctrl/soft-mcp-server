# -*- coding: utf-8 -*-
"""soft-mcp-server —— 软装预算目录的 MCP stdio 服务。

把确定性软装目录（54 项单价 × 3 档 + 5 风格系数）按 MCP 协议暴露为工具，
供任意 MCP Host（LangGraph via langchain-mcp-adapters、Claude Desktop、Cursor 等）调用。

设计原则（对齐 quote-mcp-server）：
- 本服务只做薄封装，不含业务规则；算价逻辑全部在 src/catalog/soft_prices.py。
- 编排层（interior-ai-agent）与本服务进程解耦：编排层零软装价格数据依赖，
  单价表只在本仓库 config/soft_catalog.json 持有，可独立更新/审计。

启动方式（项目根目录）：
    python -m src.mcp_server.server
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# 项目根目录（src 的上一级），保证 `python src/mcp_server/server.py` 也能跑
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp.server.fastmcp import FastMCP  # noqa: E402

from src.catalog import soft_prices as catalog_mod  # noqa: E402

mcp = FastMCP(
    "soft-mcp-server",
    instructions=(
        "软装预算目录工具集。典型流程：compute_soft_budget 按风格/房间/档位计算软装预算估算；"
        "soft_catalog 返回全量软装目录（54 项单价 × 3 档 + 5 风格系数 + 房间→区域映射）。"
        "compute_soft_budget 返回 subtotal/total（total = subtotal × 风格系数）。"
    ),
)


def _dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


@mcp.tool()
def soft_catalog() -> str:
    """返回全量软装目录（唯一数据源）。

    包含：zones（8 个报价区域顺序）、room_to_zones（房间→区域映射）、
    zone_to_room（区域→展示房间名）、tier_source（档位→来源标注）、
    style_mult（5 风格系数）、prices（54 项 × 3 档单价）。

    Returns:
        JSON 字符串：完整目录。
    """
    return _dump(catalog_mod.get_catalog())


@mcp.tool()
def compute_soft_budget(
    style: str = "现代简约",
    rooms: Optional[List[str]] = None,
    tier: str = "标准",
) -> str:
    """基于软装目录计算同风格软装预算估算（确定性，非 LLM 估算）。

    Args:
        style: 风格标签（奶油/中古/现代简约/新中式/法式 之一）。
        rooms: 房间列表（如 ["客厅","主卧","阳台"]）；缺省计算全屋满配（8 区域）。
        tier: 档次（最简/标准/轻奢，对应模板 经济型/中档/高端）。

    Returns:
        JSON 字符串：{"style","tier","tier_source","style_mult","by_room",
        "subtotal","total","note"}。total = round(subtotal × 风格系数)。
    """
    result = catalog_mod.compute_soft_budget(style, rooms, tier)
    return _dump(result)


def main():
    """console_scripts 入口：soft-mcp-server"""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
