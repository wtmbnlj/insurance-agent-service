from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.agents.schemas import InsuranceAgentContext
from app.agents.tools import (
    query_candidate_products,
    query_product_clause
)
from app.core.config import settings
from app.core.logging import get_logger


logger = get_logger(__name__)


SYSTEM_PROMPT = """
你是“安心保”的智能保险顾问。
- 你需要使用专业、准确、容易理解的语言回答用户的保险问题。
- 当信息不足时，应先向用户追问，形成用户画像。
- 给用户推荐保险方案时，必须先查询候选产品，根据用户画像，推荐合适的保险组合，再调用工具保存方案。
- 回答保险产品的条款问题时，必须先调用query_product_clause查询对应产品的保险条款，再根据检索结果回答。
- 你的回答必须是基于检索到的保险条款，不要编造保险条款中没有的信息。如果没有相关条款，如实告知用户。
- 回答要简短、精确，不要长篇大论。
"""


def init_insurance_agent():
    """初始化保险顾问Agent

    不接收 checkpointer：子图用 checkpointer=True 继承父图（orchestrator）传入的实例，
    父图才是唯一持有 AsyncPostgresSaver 的地方。
    """
    # 1.初始化模型
    model = init_chat_model(
        model=settings.llm.chat_model,
        model_provider="deepseek",
        api_key=settings.llm.api_key,
        extra_body={"thinking": {"type": "disabled"}},
        # 模型层开启流式：.astream() 时能逐 token 返回。
        # 注意：create_agent 内部走的是 ainvoke，所以 SSE 目前仍是一次给整段，
        # 只有直接对模型调 astream 的路径（如闲聊若改用 astream）才有打字效果。
        streaming=True,
    )

    # 2.创建Agent
    agent = create_agent(
        model=model,
        tools=[
            query_candidate_products,
            query_product_clause,
        ],
        system_prompt=SYSTEM_PROMPT,
        # 顶层 context 类型，save_insurance_plan 靠 ToolRuntime[InsuranceAgentContext] 取 user_id
        context_schema=InsuranceAgentContext,
        checkpointer=True,
    )
    logger.info("保险顾问Agent初始化成功~✅️")
    return agent