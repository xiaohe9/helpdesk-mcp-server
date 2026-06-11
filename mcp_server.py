"""IT 支持 MCP Server — 提供知识库检索、工单查询、密码重置与人工转接工具"""

from __future__ import annotations

import logging
import secrets
import string
from datetime import datetime, timezone
from typing import Any

from mcp.server.fastmcp import FastMCP

from it_support_data import KB_ARTICLES, SUPPORTED_SERVICES, TICKETS

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%SZ",
)
logger = logging.getLogger(__name__)

mcp = FastMCP("IT Support")


def _generate_temp_password(length: int = 12) -> str:
    """生成符合策略的临时密码"""
    alphabet = string.ascii_letters + string.digits + "!@#$%"
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(length))
        if (
            any(c.islower() for c in password)
            and any(c.isupper() for c in password)
            and any(c.isdigit() for c in password)
            and any(c in "!@#$%" for c in password)
        ):
            return password


def _search_kb_articles(query: str) -> list[dict[str, str]]:
    """根据关键词匹配知识库文章"""
    query_lower = query.lower().strip()
    if not query_lower:
        return []

    matched: list[tuple[int, dict[str, str]]] = []
    for article in KB_ARTICLES:
        score = 0
        if query_lower in article["title"].lower():
            score += 3
        for keyword in article["keywords"]:
            if keyword.lower() in query_lower or query_lower in keyword.lower():
                score += 2
        if score > 0:
            matched.append(
                (
                    score,
                    {
                        "id": article["id"],
                        "title": article["title"],
                        "solution": article["solution"],
                        "source": article["source"],
                    },
                )
            )

    matched.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in matched]


@mcp.tool()
def search_kb(query: str) -> dict[str, Any]:
    """检索 IT 知识库，返回匹配的解决方案和来源。

    Args:
        query: 用户问题或关键词，如「VPN连接失败」「打印机故障」
    """
    try:
        logger.info("检索知识库: query=%s", query)
        results = _search_kb_articles(query)

        if not results:
            logger.warning("知识库无匹配结果: query=%s", query)
            return {
                "success": False,
                "query": query,
                "message": "未找到相关知识库条目，建议转人工或提交工单",
                "results": [],
            }

        logger.info("知识库检索成功: query=%s, count=%d", query, len(results))
        return {
            "success": True,
            "query": query,
            "count": len(results),
            "results": results,
        }
    except Exception as exc:
        logger.exception("知识库检索失败: query=%s", query)
        return {
            "success": False,
            "query": query,
            "error": str(exc),
            "message": "知识库检索时发生内部错误",
        }


@mcp.tool()
def query_ticket(ticket_id: str) -> dict[str, Any]:
    """查询工单状态、处理人及更新时间。

    Args:
        ticket_id: 工单编号，如 T-001 ~ T-005
    """
    try:
        normalized_id = ticket_id.strip().upper()
        logger.info("查询工单: ticket_id=%s", normalized_id)

        ticket = TICKETS.get(normalized_id)
        if ticket is None:
            logger.warning("工单不存在: ticket_id=%s", normalized_id)
            return {
                "success": False,
                "ticket_id": normalized_id,
                "message": f"工单 {normalized_id} 不存在，有效编号为 T-001 ~ T-005",
            }

        logger.info(
            "工单查询成功: ticket_id=%s, status=%s, handler=%s",
            normalized_id,
            ticket["status"],
            ticket["handler"],
        )
        return {
            "success": True,
            **ticket,
        }
    except Exception as exc:
        logger.exception("工单查询失败: ticket_id=%s", ticket_id)
        return {
            "success": False,
            "ticket_id": ticket_id,
            "error": str(exc),
            "message": "工单查询时发生内部错误",
        }


@mcp.tool()
def reset_password(service: str, username: str) -> dict[str, Any]:
    """重置指定服务的用户密码，返回临时密码和操作结果。

    Args:
        service: 服务名称，支持 email / vpn / ad / oa / gitlab
        username: 需要重置密码的用户名
    """
    try:
        service_key = service.strip().lower()
        user = username.strip()
        logger.info("重置密码: service=%s, username=%s", service_key, user)

        if not user:
            logger.warning("用户名为空")
            return {
                "success": False,
                "service": service_key,
                "username": user,
                "message": "用户名不能为空",
            }

        service_info = SUPPORTED_SERVICES.get(service_key)
        if service_info is None:
            supported = ", ".join(SUPPORTED_SERVICES.keys())
            logger.warning("不支持的服务: service=%s", service_key)
            return {
                "success": False,
                "service": service_key,
                "username": user,
                "message": f"不支持的服务「{service}」，可用服务: {supported}",
            }

        temp_password = _generate_temp_password()
        expires_at = datetime.now(timezone.utc).isoformat()

        logger.info("密码重置成功: service=%s, username=%s", service_key, user)
        return {
            "success": True,
            "service": service_info["display_name"],
            "username": user,
            "temp_password": temp_password,
            "expires_at": expires_at,
            "message": (
                f"{service_info['display_name']} 密码已重置，"
                "请使用临时密码登录并立即修改。"
            ),
        }
    except Exception as exc:
        logger.exception("密码重置失败: service=%s, username=%s", service, username)
        return {
            "success": False,
            "service": service,
            "username": username,
            "error": str(exc),
            "message": "密码重置时发生内部错误",
        }


@mcp.tool()
def escalate_human(reason: str) -> dict[str, Any]:
    """转接人工客服，生成对话摘要并返回预估等待时间。

    Args:
        reason: 转人工原因或当前问题描述
    """
    try:
        reason_text = reason.strip()
        logger.info("转人工处理: reason=%s", reason_text)

        if not reason_text:
            logger.warning("转人工原因为空")
            return {
                "success": False,
                "message": "转人工原因不能为空",
            }

        queue_id = f"Q-{secrets.token_hex(3).upper()}"
        summary = (
            f"【对话摘要】用户请求人工协助。\n"
            f"原因: {reason_text}\n"
            f"时间: {datetime.now(timezone.utc).isoformat()}\n"
            f"建议处理方向: 根据用户描述优先排查知识库未覆盖的个性化问题。"
        )

        # 根据原因长度模拟不同等待时间
        wait_minutes = 3 if len(reason_text) < 50 else 5
        if any(kw in reason_text for kw in ("紧急", "urgent", "无法工作", "宕机")):
            wait_minutes = 2

        logger.info("转人工成功: queue_id=%s, wait_minutes=%d", queue_id, wait_minutes)
        return {
            "success": True,
            "queue_id": queue_id,
            "summary": summary,
            "estimated_wait_minutes": wait_minutes,
            "message": f"已加入人工队列，预计等待约 {wait_minutes} 分钟",
        }
    except Exception as exc:
        logger.exception("转人工失败: reason=%s", reason)
        return {
            "success": False,
            "reason": reason,
            "error": str(exc),
            "message": "转人工时发生内部错误",
        }


if __name__ == "__main__":
    logger.info("启动 IT Support MCP Server (stdio)")
    mcp.run()
