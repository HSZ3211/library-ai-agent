"""图书馆智能服务 Agent（FastAPI）。

该服务只负责理解、检索、工具编排与提案，不直接访问业务数据库。
所有业务读写都通过 Spring Boot 的 /internal/agent/** 接口完成。
"""

__version__ = "0.1.0"
