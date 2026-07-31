# syntax=docker/dockerfile:1
# ============================================================
# soft-mcp-server · 软装预算目录 MCP 服务
# ------------------------------------------------------------
# 本服务以 stdio 模式运行，由 MCP Host（Claude Desktop / Cursor /
# interior-ai-agent）作为子进程拉起；不暴露任何网络端口，因此
# 无需 EXPOSE，也无需在 docker-compose 里映射端口。
#
# 构建：  docker build -t soft-mcp-server .
# 运行：  docker run --rm -i soft-mcp-server        （-i 保持 stdio；后台由 Host 接管）
# ============================================================
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 唯一运行时依赖：mcp（含 FastMCP）。无需 ezdxf/shapely/networkx。
RUN pip install --no-cache-dir "mcp>=1.0"

# 复制源码与目录（config/soft_catalog.json 是单价表唯一数据源）
COPY src ./src
COPY config ./config

# stdio 入口：由 MCP Host 以子进程方式拉起
CMD ["python", "-m", "src.mcp_server.server"]
