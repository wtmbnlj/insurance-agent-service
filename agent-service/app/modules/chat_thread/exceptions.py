from app.core.exceptions import ApplicationError

class ChatThreadNotFoundError(ApplicationError):
    """聊天线程不存在异常"""
    status_code: int = 400
    code: str = "CHAT_THREAD_NOT_FOUND"
    message: str = "聊天线程不存在"