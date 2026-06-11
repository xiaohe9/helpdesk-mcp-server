"""Flask 健康检查应用"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Tuple

from flask import Flask, Response, jsonify, request

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%SZ",
)
logger = logging.getLogger(__name__)


def create_app() -> Flask:
    """创建并配置 Flask 应用实例"""
    app = Flask(__name__)

    @app.before_request
    def log_request() -> None:
        """记录每个入站请求"""
        logger.info("请求: %s %s", request.method, request.path)

    @app.route("/health", methods=["GET"])
    def health_check() -> Tuple[Response, int]:
        """健康检查接口，返回服务状态与当前 UTC 时间戳"""
        try:
            timestamp: str = datetime.now(timezone.utc).isoformat()
            payload: dict[str, str] = {
                "status": "ok",
                "timestamp": timestamp,
            }
            logger.info("健康检查成功: %s", timestamp)
            return jsonify(payload), 200
        except Exception:
            logger.exception("健康检查处理失败")
            raise

    @app.errorhandler(404)
    def not_found(error: Any) -> Tuple[Response, int]:
        """处理 404 资源不存在"""
        logger.warning("资源不存在: %s %s", request.method, request.path)
        return jsonify({"error": "资源不存在", "path": request.path}), 404

    @app.errorhandler(405)
    def method_not_allowed(error: Any) -> Tuple[Response, int]:
        """处理 405 方法不允许"""
        logger.warning("方法不允许: %s %s", request.method, request.path)
        return jsonify({"error": "方法不允许", "method": request.method}), 405

    @app.errorhandler(500)
    def internal_error(error: Any) -> Tuple[Response, int]:
        """处理 500 服务器内部错误"""
        logger.error("服务器内部错误: %s", error)
        return jsonify({"error": "服务器内部错误"}), 500

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception) -> Tuple[Response, int]:
        """捕获未预期的异常"""
        logger.exception("未预期异常: %s", error)
        return jsonify({"error": "服务器内部错误"}), 500

    return app


app = create_app()


if __name__ == "__main__":
    logger.info("启动 Flask 应用")
    app.run(host="0.0.0.0", port=5000, debug=False)
