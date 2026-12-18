from pydantic import BaseModel, ConfigDict
from typing import TypeVar, Generic

class BaseSchema(BaseModel):
    """基础请求响应模型"""
    model_config = ConfigDict(from_attributes=True)

T = TypeVar("T")

class PageResult(BaseSchema,Generic[T]):
    items: list[T]
    page: int
    page_size: int
    total: int
    