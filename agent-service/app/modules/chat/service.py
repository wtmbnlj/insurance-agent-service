from typing import AsyncIterator

from fastapi.sse import ServerSentEvent
from langchain_core.messages import BaseMessage, HumanMessage
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.schemas import InsuranceAgentContext
from app.modules.chat.schemas import ChatRequest
from app.modules.chat_thread.exceptions import ChatThreadNotFoundError
from app.modules.chat_thread.repository import ChatThreadRepository


class ChatService:
    def __init__(self, session: AsyncSession, agent: CompiledStateGraph):
        self.repository = ChatThreadRepository(session)
        self.agent = agent

    async def chat_stream(
        self,
        user_id: int,
        request: ChatRequest,
    ) -> AsyncIterator[ServerSentEvent]:
        # 1.校验会话是否属于当前用户
        chat_thread = await self.repository.required_owner(
            user_id,
            request.thread_id,
        )
        if chat_thread is None:
            raise ChatThreadNotFoundError

        config = {"configurable": {"thread_id": str(request.thread_id)}}
        context = InsuranceAgentContext(user_id=user_id)

        # 2.组装输入
        # 带 decision 说明用户在确认卡片上点了按钮，用 Command(resume=...) 恢复中断的图；
        # 否则是一条新消息。
        if request.decision is not None:
            _input: dict | Command = Command(resume=request.decision)
        else:
            _input = {"messages": [HumanMessage(content=request.message or "")]}

        # 3.调用 Agent
        # version="v3" 时返回的是 coroutine，必须先 await；
        # context 只能作关键字传（第三个位置参数是 version）
        stream = await self.agent.astream_events(
            _input,
            config,
            version="v3",
            context=context,
        )

        # 4.转发模型输出
        # v3 的 messages 事件是 dict 协议，params.data[0] 有三种形态：
        #   ① {'event': 'content-block-delta', 'delta': {'type': 'text-delta', 'text': ...}}
        #      模型开了流式：正文就在这里，逐 token
        #   ② {'event': 'content-block-finish', 'content': {'type': 'text', 'text': 整段}}
        #      流式结束时给整段；模型没开流式时也只会有这个
        #   ③ (AIMessage, metadata) 元组：非流式节点的完整消息
        #
        # 去重逻辑：同一条消息如果已经用 delta 发过，就不再把 finish 的整段发一遍，
        # 否则前端会把整段回答收到两遍。按 namespace 记账，主图和子图互不干扰。
        current_msg: dict[tuple, str | None] = {}
        streamed: set[str] = set()

        async for event in stream:
            if not isinstance(event, dict) or event.get("method") != "messages":
                continue

            params = event.get("params") or {}
            ns = tuple(params.get("namespace") or ())
            payload = params.get("data")
            item = payload[0] if isinstance(payload, (list, tuple)) and payload else payload

            # 形态③：完整消息（节点里用 ainvoke 时走这条）
            if isinstance(item, BaseMessage):
                text = item.text
                if text and getattr(item, "id", None) not in streamed:
                    yield ServerSentEvent(data=text, event="message")
                continue

            if not isinstance(item, dict):
                continue

            kind = item.get("event")

            if kind == "message-start":
                # 记下这个 namespace 当前输出的消息 id
                current_msg[ns] = item.get("id")

            elif kind == "content-block-delta":
                delta = item.get("delta") or {}
                if delta.get("type") != "text-delta":
                    # 工具调用的参数增量（tool-call-delta）不推给用户
                    continue
                text = delta.get("text") or ""
                if not text:
                    continue
                message_id = current_msg.get(ns)
                if message_id:
                    streamed.add(message_id)
                yield ServerSentEvent(data=text, event="message")

            elif kind == "content-block-finish":
                # 兜底：模型没开流式、或某个块没吐过增量时，把整段补发出去
                content = item.get("content") or {}
                if content.get("type") != "text":
                    # tool_call 块跳过
                    continue
                text = content.get("text") or ""
                if not text:
                    continue
                if current_msg.get(ns) in streamed:
                    continue
                yield ServerSentEvent(data=text, event="message")

        # 5.结束标识，前端据此关闭连接
        yield ServerSentEvent(data="[DONE]", event="done")
