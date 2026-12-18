from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.chat_thread.models import ChatThread
from fastapi import HTTPException
from sqlalchemy import select

class ChatThreadRepository:

    def __init__(self, session: AsyncSession):
        self.session = session

    async def add(self,chat_thread:ChatThread) -> ChatThread:
        """添加客服会话"""
        self.session.add(chat_thread)

    async def list_by_user_id(self,user_id:int):
        """根据用户ID查询客服会话列表"""
        threads = await self.session.scalars(
            select(ChatThread)
            .where(ChatThread.user_id == user_id)
            .order_by(ChatThread.updated_at.desc(),ChatThread.created_at.desc())
        ) 
        return threads.all()

    async def required_owner(self,user_id:int,id:str):
        """根据用户ID和会话ID查询客服会话"""
        thread = await self.session.scalar(
            select(ChatThread)
            .where(ChatThread.id == id,ChatThread.user_id == user_id)
        )
        if not thread:
            raise HTTPException(status_code=404,detail="客服会话不存在")
        return thread
    
    async def delete(self, thread: ChatThread) -> None:
        await self.session.delete(thread)
        