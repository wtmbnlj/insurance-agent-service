from dataclasses import dataclass
from typing import Literal

from langgraph.graph import MessagesState
from pydantic import BaseModel, Field

# 路由意图常量
Intent = Literal[
    "chitchat",
    "recommendation_plan",
    "claim",
    "human_handoff",
    "fallback",
]


class RouteResult(BaseModel):
    """意图识别结果"""

    intent: Intent = Field(description="本轮消息应该进入的工作流")
    reason: str = Field(description="判断该意图的理由")


class InsuranceAgentState(MessagesState):
    """保险顾问主Graph状态"""

    previous_workflow: Intent
    active_workflow: Intent


@dataclass
class InsuranceAgentContext:
    """每次请求的运行时上下文。

    通过 graph.astream_events(..., context=InsuranceAgentContext(user_id=...)) 传入，
    节点里用 Runtime[Ctx]、工具里用 ToolRuntime[Ctx] 取到 runtime.context.user_id。
    注意：它不是 State，不进 checkpoint，不参与消息历史。
    """

    user_id: int