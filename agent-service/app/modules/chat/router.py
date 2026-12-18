from fastapi import APIRouter
from app.modules.chat.schemas import ChatRequest
from app.modules.chat.service import ChatService
from sqlalchemy.ext.asyncio import AsyncSession
from app.infra.database import get_session
from fastapi import Depends,Request,Header
from typing import Annotated
from fastapi.sse import EventSourceResponse
from fastapi.sse import ServerSentEvent



router = APIRouter(prefix="/api/v1/chat",tags=["与ai对话接口"])

def get_chat_service(http_request: Request,session: AsyncSession=Depends(get_session)):
    agent = http_request.app.state.agent
    return ChatService(session,agent)

@router.post("",response_class=EventSourceResponse)
async def chat(request: ChatRequest,user_id: Annotated[int,Header(alias="x-user-id")],service: ChatService=Depends(get_chat_service)):
    """与客服对话（SSE 流式）"""
    # 注意顺序：ChatService.chat_stream(user_id, request)
    async for sse in service.chat_stream(user_id, request):
        yield sse
   
