from langchain.messages import HumanMessage,AIMessage,SystemMessage

from app.modules.chat_thread.repository import ChatThreadRepository
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.chat_thread.models import ChatThread
from app.modules.chat_thread.exceptions import ChatThreadNotFoundError
from uuid import UUID
from langgraph.graph.state import CompiledStateGraph
from app.modules.chat_thread.schemas import ChatMessageResponse,ChatHistoryResponse



class ChatThreadService:
    def __init__(self, session: AsyncSession, agent: CompiledStateGraph):
        self.session = session
        self.repository = ChatThreadRepository(session)
        self.agent = agent

    async def add(self,user_id:int,title:str) -> ChatThread:
        """添加客服会话"""
        async with self.session.begin():
            chat_thread = ChatThread(
                user_id=user_id,
                title=title
            )
            await self.repository.add(chat_thread)
            return chat_thread
    
    async def list_by_user(self,user_id:int):
        """根据用户ID查询客服会话列表"""
        return await self.repository.list_by_user_id(user_id)

    async def rename(self,user_id:int,thread_id:str,title:str) -> ChatThread:
        """重命名客服会话"""
        async with self.session.begin():
            chat_thread = await self.repository.required_owner(user_id,thread_id)
            # 2.更新客服会话标题
            if not chat_thread:
                raise ChatThreadNotFoundError
            chat_thread.title = title
            #手动刷新
            await self.session.flush()
            await self.session.refresh(chat_thread)
            return chat_thread

    async def delete(
        self,
        thread_id: UUID,
        user_id: int,
    ) -> None:
        """删除客服会话"""
        async with self.session.begin():
            thread = await self.repository.required_owner(user_id,thread_id)
            if thread is None:
                raise ChatThreadNotFoundError
            await self.agent.checkpointer.adelete_thread(thread_id)

            await self.repository.delete(thread)

    async def get_chat_history(
            self,user_id:int,thread_id:str
    ):
        chat_thread = await self.repository.required_owner(user_id,thread_id)
        if not chat_thread:
            raise ChatThreadNotFoundError
        config={"configurable":{"thread_id":thread_id}}
        state_snapshot = await self.agent.aget_state(config)
        messages = []
        for message in state_snapshot.values.get("messages",[]):
            if isinstance(message,HumanMessage):
                role = "user"
            elif isinstance(message,AIMessage):
                role = "assistant"
            else:
                continue
            if message.text:
                messages.append(ChatMessageResponse(
                    role=role,
                    content=message.text
                ))

        return ChatHistoryResponse(
            thread_id=thread_id,
            messages=messages
        )
