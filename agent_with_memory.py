"""IT 支持 Agent — LangGraph 编排 Tool 调用，SQLite 记录对话记忆"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from mcp_server import escalate_human, query_ticket, reset_password, search_kb

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%SZ",
)
logger = logging.getLogger(__name__)

ToolName = Literal[
    "search_kb",
    "query_ticket",
    "reset_password",
    "escalate_human",
]

_TICKET_PATTERN = re.compile(r"T-\d{3}", re.IGNORECASE)
_USERNAME_PATTERN = re.compile(
    r"(?:用户(?:名)?|账号|username)[：:\s]*([A-Za-z0-9_.-]+)",
    re.IGNORECASE,
)
_DEFAULT_DB_PATH = Path(__file__).parent / "conversations.db"


class AgentState(TypedDict):
    """LangGraph 状态定义"""

    session_id: str
    user_input: str
    selected_tool: str
    tool_args: dict[str, Any]
    tool_result: dict[str, Any]
    response: str
    error: str | None


class ConversationMemory:
    """SQLite 对话记忆模块"""

    def __init__(self, db_path: str | Path = _DEFAULT_DB_PATH) -> None:
        self._db_path = Path(db_path)
        self._init_db()

    def _init_db(self) -> None:
        """初始化数据库表结构"""
        try:
            with sqlite3.connect(self._db_path) as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS conversations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_id TEXT NOT NULL,
                        role TEXT NOT NULL,
                        content TEXT NOT NULL,
                        tool_name TEXT,
                        created_at TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_session_created
                    ON conversations (session_id, created_at)
                    """
                )
            logger.info("对话记忆数据库就绪: path=%s", self._db_path)
        except sqlite3.Error:
            logger.exception("初始化对话记忆数据库失败")
            raise

    def save_message(
        self,
        session_id: str,
        role: str,
        content: str,
        tool_name: str | None = None,
    ) -> None:
        """保存一条对话记录"""
        try:
            created_at = datetime.now(timezone.utc).isoformat()
            with sqlite3.connect(self._db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO conversations
                        (session_id, role, content, tool_name, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (session_id, role, content, tool_name, created_at),
                )
            logger.info(
                "保存对话: session=%s, role=%s, tool=%s",
                session_id,
                role,
                tool_name,
            )
        except sqlite3.Error:
            logger.exception("保存对话失败: session=%s", session_id)
            raise

    def get_history(
        self,
        session_id: str,
        limit: int = 20,
    ) -> list[dict[str, str | None]]:
        """获取指定会话的历史对话"""
        try:
            with sqlite3.connect(self._db_path) as conn:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    """
                    SELECT role, content, tool_name, created_at
                    FROM conversations
                    WHERE session_id = ?
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (session_id, limit),
                ).fetchall()

            history = [
                {
                    "role": str(row["role"]),
                    "content": str(row["content"]),
                    "tool_name": row["tool_name"],
                    "created_at": str(row["created_at"]),
                }
                for row in reversed(rows)
            ]
            logger.info(
                "读取对话历史: session=%s, count=%d",
                session_id,
                len(history),
            )
            return history
        except sqlite3.Error:
            logger.exception("读取对话历史失败: session=%s", session_id)
            raise


def route_user_input(user_input: str) -> tuple[ToolName, dict[str, Any]]:
    """根据用户输入规则路由到对应 Tool"""
    text = user_input.strip()
    text_lower = text.lower()

    # 工单查询：匹配 T-001 格式或「工单」关键词
    ticket_match = _TICKET_PATTERN.search(text)
    if ticket_match or "工单" in text:
        ticket_id = ticket_match.group(0).upper() if ticket_match else "T-001"
        return "query_ticket", {"ticket_id": ticket_id}

    # 密码重置：匹配密码相关关键词
    password_keywords = ("密码", "重置", "reset password", "忘记密码")
    if any(kw in text_lower for kw in password_keywords):
        service = "email"
        if "vpn" in text_lower:
            service = "vpn"
        elif "gitlab" in text_lower:
            service = "gitlab"
        elif "oa" in text_lower:
            service = "oa"
        elif "域" in text or "ad" in text_lower:
            service = "ad"

        username_match = _USERNAME_PATTERN.search(text)
        username = username_match.group(1) if username_match else "user"
        return "reset_password", {"service": service, "username": username}

    # 转人工
    escalate_keywords = ("人工", "转接", "客服", "投诉", "解决不了")
    if any(kw in text for kw in escalate_keywords):
        return "escalate_human", {"reason": text}

    # 默认走知识库检索
    return "search_kb", {"query": text}


def _format_tool_response(tool_name: str, result: dict[str, Any]) -> str:
    """将 Tool 返回结构格式化为用户可读文本"""
    if not result.get("success", False):
        return result.get("message", "操作失败，请稍后重试。")

    if tool_name == "search_kb":
        lines = [f"找到 {result.get('count', 0)} 条相关知识："]
        for item in result.get("results", []):
            lines.append(f"\n【{item['title']}】({item['source']})")
            lines.append(item["solution"])
        return "\n".join(lines)

    if tool_name == "query_ticket":
        return (
            f"工单 {result['ticket_id']}：{result['title']}\n"
            f"状态：{result['status']} | 处理人：{result['handler']}\n"
            f"优先级：{result['priority']} | 更新时间：{result['updated_at']}"
        )

    if tool_name == "reset_password":
        return (
            f"{result['message']}\n"
            f"服务：{result['service']}\n"
            f"用户名：{result['username']}\n"
            f"临时密码：{result['temp_password']}\n"
            f"过期时间：{result['expires_at']}"
        )

    if tool_name == "escalate_human":
        return (
            f"{result['message']}\n"
            f"队列号：{result['queue_id']}\n"
            f"{result['summary']}"
        )

    return json.dumps(result, ensure_ascii=False)


class ITSupportAgent:
    """IT 支持 Agent，使用 LangGraph 编排 Tool 与记忆模块"""

    def __init__(
        self,
        session_id: str = "default",
        db_path: str | Path = _DEFAULT_DB_PATH,
    ) -> None:
        self.session_id = session_id
        self.memory = ConversationMemory(db_path)
        self.graph = self._build_graph()
        logger.info("IT Support Agent 已创建: session=%s", session_id)

    def _build_graph(self) -> Any:
        """构建 LangGraph 状态图"""
        graph = StateGraph(AgentState)

        graph.add_node("router", self._router_node)
        graph.add_node("execute_tool", self._execute_tool_node)
        graph.add_node("save_memory", self._save_memory_node)

        graph.add_edge(START, "router")
        graph.add_edge("router", "execute_tool")
        graph.add_edge("execute_tool", "save_memory")
        graph.add_edge("save_memory", END)

        return graph.compile()

    def _router_node(self, state: AgentState) -> dict[str, Any]:
        """路由节点：判断应调用哪个 Tool"""
        try:
            user_input = state["user_input"]
            tool_name, tool_args = route_user_input(user_input)
            logger.info(
                "路由决策: session=%s, tool=%s, args=%s",
                state["session_id"],
                tool_name,
                tool_args,
            )
            return {
                "selected_tool": tool_name,
                "tool_args": tool_args,
                "error": None,
            }
        except Exception as exc:
            logger.exception("路由节点失败: session=%s", state["session_id"])
            return {
                "selected_tool": "search_kb",
                "tool_args": {"query": state["user_input"]},
                "error": str(exc),
            }

    def _execute_tool_node(self, state: AgentState) -> dict[str, Any]:
        """执行节点：调用选定的 Tool"""
        tool_name = state["selected_tool"]
        tool_args = state["tool_args"]

        try:
            logger.info(
                "执行 Tool: session=%s, tool=%s",
                state["session_id"],
                tool_name,
            )

            if tool_name == "search_kb":
                result = search_kb(**tool_args)
            elif tool_name == "query_ticket":
                result = query_ticket(**tool_args)
            elif tool_name == "reset_password":
                result = reset_password(**tool_args)
            elif tool_name == "escalate_human":
                result = escalate_human(**tool_args)
            else:
                raise ValueError(f"未知 Tool: {tool_name}")

            response = _format_tool_response(tool_name, result)
            return {
                "tool_result": result,
                "response": response,
                "error": None,
            }
        except Exception as exc:
            logger.exception(
                "Tool 执行失败: session=%s, tool=%s",
                state["session_id"],
                tool_name,
            )
            return {
                "tool_result": {"success": False, "error": str(exc)},
                "response": f"处理请求时发生错误：{exc}",
                "error": str(exc),
            }

    def _save_memory_node(self, state: AgentState) -> dict[str, Any]:
        """记忆节点：将本轮对话写入 SQLite"""
        try:
            self.memory.save_message(
                session_id=state["session_id"],
                role="user",
                content=state["user_input"],
            )
            self.memory.save_message(
                session_id=state["session_id"],
                role="assistant",
                content=state["response"],
                tool_name=state["selected_tool"],
            )
            return {}
        except Exception as exc:
            logger.exception("保存记忆失败: session=%s", state["session_id"])
            return {"error": str(exc)}

    def chat(self, user_input: str) -> str:
        """处理用户输入并返回 Agent 回复"""
        try:
            if not user_input.strip():
                logger.warning("收到空输入: session=%s", self.session_id)
                return "请输入您的问题。"

            initial_state: AgentState = {
                "session_id": self.session_id,
                "user_input": user_input.strip(),
                "selected_tool": "",
                "tool_args": {},
                "tool_result": {},
                "response": "",
                "error": None,
            }

            final_state = self.graph.invoke(initial_state)
            response = final_state.get("response", "未能生成回复。")
            logger.info("对话完成: session=%s", self.session_id)
            return response

        except Exception as exc:
            logger.exception("Agent 对话失败: session=%s", self.session_id)
            return f"系统错误：{exc}"

    def get_history(self, limit: int = 20) -> list[dict[str, str | None]]:
        """获取当前会话对话历史"""
        return self.memory.get_history(self.session_id, limit=limit)


if __name__ == "__main__":
    agent = ITSupportAgent(session_id="demo-session")

    test_inputs = [
        "VPN连接失败怎么办？",
        "查询工单 T-002 的状态",
        "帮我重置邮箱密码，用户名 zhangsan",
        "这个问题解决不了，转人工客服",
    ]

    print("=== IT Support Agent 演示 ===\n")
    for user_msg in test_inputs:
        print(f"用户: {user_msg}")
        reply = agent.chat(user_msg)
        print(f"助手: {reply}\n")

    print("=== 对话历史 ===")
    for record in agent.get_history():
        tool_info = f" [{record['tool_name']}]" if record["tool_name"] else ""
        print(f"{record['created_at']} {record['role']}{tool_info}: {record['content'][:60]}...")
