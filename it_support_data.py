"""IT 支持系统模拟数据"""

from __future__ import annotations

from typing import TypedDict


class KBArticle(TypedDict):
    """知识库文章结构"""

    id: str
    title: str
    keywords: list[str]
    solution: str
    source: str


class TicketInfo(TypedDict):
    """工单信息结构"""

    ticket_id: str
    title: str
    status: str
    handler: str
    priority: str
    created_at: str
    updated_at: str


class ServiceInfo(TypedDict):
    """可重置密码的服务信息"""

    name: str
    display_name: str


# IT 知识库模拟数据
KB_ARTICLES: list[KBArticle] = [
    {
        "id": "KB-001",
        "title": "VPN 连接失败排查",
        "keywords": ["vpn", "连接", "失败", "无法连接", "远程"],
        "solution": (
            "1. 确认网络连接正常，尝试访问内网门户；\n"
            "2. 检查 VPN 客户端是否为最新版本，必要时重新安装；\n"
            "3. 清除 VPN 缓存：设置 → 高级 → 重置连接；\n"
            "4. 如提示证书错误，联系 IT 重新签发设备证书；\n"
            "5. 仍无法连接请提交工单并附上错误截图。"
        ),
        "source": "IT知识库 > 网络接入 > VPN",
    },
    {
        "id": "KB-002",
        "title": "企业邮箱重置密码",
        "keywords": ["邮箱", "密码", "重置", "邮件", "outlook", "exchange"],
        "solution": (
            "1. 访问 https://password.company.com 自助重置；\n"
            "2. 使用企业微信「IT服务」→「邮箱密码重置」；\n"
            "3. 新密码需满足：至少12位，含大小写字母、数字和特殊字符；\n"
            "4. 重置后需在 Outlook/手机邮箱中重新登录；\n"
            "5. 如账号被锁定，等待15分钟后重试或联系 IT 解锁。"
        ),
        "source": "IT知识库 > 账号权限 > 邮箱",
    },
    {
        "id": "KB-003",
        "title": "打印机故障处理",
        "keywords": ["打印机", "打印", "卡纸", "离线", "无法打印", "墨盒"],
        "solution": (
            "1. 确认打印机电源及网络连接正常，面板无报错；\n"
            "2. 在电脑上删除并重新添加打印机；\n"
            "3. 卡纸时按面板指引取纸，勿强行拉扯；\n"
            "4. 检查墨粉/硒鼓余量，不足时提交耗材申请；\n"
            "5. 共享打印机问题请记录 IP 地址后联系楼层 IT 支持。"
        ),
        "source": "IT知识库 > 办公设备 > 打印机",
    },
    {
        "id": "KB-004",
        "title": "电脑无法开机或蓝屏",
        "keywords": ["开机", "蓝屏", "死机", "重启", "电脑", "笔记本"],
        "solution": (
            "1. 长按电源键10秒强制关机后重新启动；\n"
            "2. 断开所有外接设备后单独开机排查；\n"
            "3. 蓝屏记录错误代码并拍照留存；\n"
            "4. 尝试进入安全模式，卸载近期安装的软件；\n"
            "5. 硬件故障请携带设备至 IT 服务台检测。"
        ),
        "source": "IT知识库 > 硬件支持 > 电脑故障",
    },
    {
        "id": "KB-005",
        "title": "Wi-Fi 无法连接或网速慢",
        "keywords": ["wifi", "无线", "网络", "网速", "断网", "上不了网"],
        "solution": (
            "1. 确认已连接公司 Wi-Fi（Corp-Staff），非访客网络；\n"
            "2. 忘记网络后重新输入域账号密码认证；\n"
            "3. 靠近 AP 热点或切换至 5GHz 频段；\n"
            "4. 运行「网络诊断」工具自动修复；\n"
            "5. 大面积断网请查看 IT 公告或拨打热线 6666。"
        ),
        "source": "IT知识库 > 网络接入 > 无线网络",
    },
]

# 工单模拟数据 T-001 ~ T-005
TICKETS: dict[str, TicketInfo] = {
    "T-001": {
        "ticket_id": "T-001",
        "title": "VPN 频繁断开",
        "status": "处理中",
        "handler": "张三",
        "priority": "高",
        "created_at": "2026-06-08T09:15:00Z",
        "updated_at": "2026-06-10T06:30:00Z",
    },
    "T-002": {
        "ticket_id": "T-002",
        "title": "邮箱无法收发外部邮件",
        "status": "待用户确认",
        "handler": "李四",
        "priority": "中",
        "created_at": "2026-06-07T14:20:00Z",
        "updated_at": "2026-06-09T11:45:00Z",
    },
    "T-003": {
        "ticket_id": "T-003",
        "title": "三楼打印机卡纸",
        "status": "已解决",
        "handler": "王五",
        "priority": "低",
        "created_at": "2026-06-06T10:00:00Z",
        "updated_at": "2026-06-06T15:30:00Z",
    },
    "T-004": {
        "ticket_id": "T-004",
        "title": "新入职账号权限申请",
        "status": "排队中",
        "handler": "赵六",
        "priority": "中",
        "created_at": "2026-06-10T08:00:00Z",
        "updated_at": "2026-06-10T08:00:00Z",
    },
    "T-005": {
        "ticket_id": "T-005",
        "title": "笔记本电脑蓝屏",
        "status": "已关闭",
        "handler": "陈七",
        "priority": "高",
        "created_at": "2026-06-01T16:40:00Z",
        "updated_at": "2026-06-05T09:10:00Z",
    },
}

# 支持密码重置的服务列表
SUPPORTED_SERVICES: dict[str, ServiceInfo] = {
    "email": {"name": "email", "display_name": "企业邮箱"},
    "vpn": {"name": "vpn", "display_name": "VPN 账号"},
    "ad": {"name": "ad", "display_name": "域账号 (Active Directory)"},
    "oa": {"name": "oa", "display_name": "OA 系统"},
    "gitlab": {"name": "gitlab", "display_name": "GitLab"},
}
