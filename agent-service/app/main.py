from app.core.logging import configure_logging,get_logger
from app.core.config import settings
from fastapi import FastAPI,Request
import uvicorn
from contextlib import asynccontextmanager
from app.infra.database import check_database, close_database
from app.infra.checkpointer import init_checkpointer, close_checkpointer
from app.modules.product.router import router as product_router
from app.modules.chat_thread.router import router as chat_threads_router
from app.core.exceptions import ApplicationError
from fastapi.responses import JSONResponse
from app.modules.chat.router import router as chat_router
import sys
from app.agents.insurance_advisor import init_insurance_agent
from app.rag import close_rag # 导入模块就会初始化
from app.agents.orchestrator import init_insurance_orchestrator

#日志配置
configure_logging(settings.logging.level)
#获取日志记录器
logger = get_logger(__name__)

# 生命周期管理
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"【{settings.app.name}】应用启动中...")
    
    try:
        await check_database()
        checkpointer = await init_checkpointer()
        # init_insurance_orchestrator 是同步函数（只是编译图），不能 await
        app.state.agent = init_insurance_orchestrator(checkpointer)
        yield
    finally:
        logger.info("应用关闭中... ")
        close_rag()
        await close_checkpointer()
        await close_database()

app = FastAPI(
    title=settings.app.name,
    debug=settings.app.debug,
    lifespan=lifespan,
)

app.include_router(product_router)
app.include_router(chat_threads_router)
app.include_router(chat_router)


#测试结构，用于检查服务是否正常
@app.get("/healthy",summary="检查服务是否正常")
async def healthy() -> dict[str,str]:
    logger.info("检查服务是否正常")
    return {"status": "ok"}

@app.exception_handler(ApplicationError)
async def handle_exception(request: Request, exc: ApplicationError):
    logger.error(f"处理异常时出错,请求路径:{request.url},异常信息:{exc}")
    return JSONResponse(
        status_code=exc.status_code,
        content={"code":exc.code,"message":exc.message},
    )
if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.app.host,
        port=settings.app.port,
        reload=False,
        loop= "asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto",
    )
