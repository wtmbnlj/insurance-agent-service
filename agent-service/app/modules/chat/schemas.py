from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class ChatRequest(BaseModel):
    """基础对话请求"""

    thread_id: UUID
    # 普通发消息时传 message；用户在方案确认卡片上点按钮时传 decision，二者只需有一个
    message: str | None = Field(default=None, min_length=1)
    # 前端回传的决策，形如 {"action": "approve"} / {"action": "reject"}
    decision: dict | None = None

    @model_validator(mode="after")
    def check_one_of(self) -> "ChatRequest":
        if not self.message and self.decision is None:
            raise ValueError("message 与 decision 至少要提供一个")
        return self
