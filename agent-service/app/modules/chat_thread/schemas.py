from pydantic import BaseModel, Field
from datetime import datetime
from app.common.schemas import BaseSchema
from uuid import UUID
from pydantic import field_validator
from typing import Literal



class ChatThreadCreate(BaseSchema):
    """客服会话创建请求"""
    title: str = Field(default="新会话",min_length=1,max_length=200)

    @field_validator("title",mode="before")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        return value.strip()

class ChatThreadResponse(BaseSchema):
    """客服会话响应请求"""
    id: UUID
    title: str
    # 字段名必须和模型/CreateAtMixin 的属性一致（created_at/updated_at），
    # 写成 create_at 会被 from_attributes 当成不存在 → 响应校验 500
    created_at: datetime
    updated_at: datetime




class ChatMessageResponse(BaseModel):
    """历史消息"""

    role: Literal["user", "assistant"]
    content: str


class ChatHistoryResponse(BaseModel):
    """会话历史响应"""

    thread_id: UUID
    messages: list[ChatMessageResponse]
    # 前端 types.ts 里 interrupt / additional_info 是必带字段（值可以是 null）。
    # 目前后端还没实现人工确认中断，先固定返回 null，保证契约一致。
    interrupt: dict | None = None
    additional_info: dict | None = None