import httpx
from langchain_milvus import Milvus

from app.core.config import settings
from app.core.logging import get_logger
from app.infra.database import AsyncSessionFactory
from app.rag.models import ParentChunk
from app.rag.repository import ParentChunkRepository

logger = get_logger(__name__)

# DashScope 文本重排接口。
# 为什么不用 Milvus 自带的 rerank function：
# 项目用的是 Milvus v3.0.0，它的 rerank provider 只有 cohere / huggingface /
# siliconflow / tei / vllm / voyageai，没有 ali（2.5 时代才有），
# 传 provider="ali" 会直接 401 No API key。所以拿回候选后在 Python 侧调同款模型。
RERANK_URL = "https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank"
RERANK_MODEL = "gte-rerank-v2"

# 先多召回一批，再交给重排模型筛
FETCH_K = 20


async def rerank_documents(query: str, docs: list, top_n: int) -> list:
    """调 DashScope 重排候选子块。

    任何异常都退回原始顺序——重排是加分项，不能让整个检索失败。
    """
    if not docs:
        return []

    api_key = settings.rag.dashscope_api_key
    if not api_key:
        logger.warning("未配置 DASHSCOPE_API_KEY，跳过重排")
        return docs[:top_n]

    payload = {
        "model": RERANK_MODEL,
        "input": {
            "query": query,
            "documents": [doc.page_content for doc in docs],
        },
        "parameters": {"return_documents": False, "top_n": top_n},
    }

    try:
        async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
            resp = await client.post(
                RERANK_URL,
                json=payload,
                headers={"Authorization": f"Bearer {api_key}"},
            )
            resp.raise_for_status()
            results = resp.json()["output"]["results"]
    except Exception as exc:
        logger.warning("重排调用失败，退回混合检索原顺序", error=str(exc))
        return docs[:top_n]

    ranked: list = []
    for item in sorted(
        results,
        key=lambda r: r.get("relevance_score", 0),
        reverse=True,
    ):
        index = item.get("index")
        if isinstance(index, int) and 0 <= index < len(docs):
            ranked.append(docs[index])

    return ranked[:top_n] or docs[:top_n]


class ParentChunkRetriever:

    def __init__(self, vector_store: Milvus):
        self.vector_store = vector_store
        logger.info("RAG Retriever 初始化完成✅️")

    async def retrieve(self, query: str, k: int, product_id: int) -> list[ParentChunk]:
        # 1.在指定产品内混合检索（dense + BM25 sparse），多召回一批候选
        candidates = await self.vector_store.asimilarity_search(
            query=query,
            k=FETCH_K,
            expr=f"product_id == {product_id}",
        )
        if not candidates:
            return []

        # 2.重排后取前 k 个子块
        child_chunks = await rerank_documents(query, candidates, k)

        # 3.提取parent_id，并按照召回顺序去重
        parent_ids = list(
            dict.fromkeys(  # 用dict.fromkeys对parent_id滤重
                child.metadata["parent_id"] for child in child_chunks
            )
        )
        if not parent_ids:
            return []

        # 4.根据parent_id批量查询父块
        async with AsyncSessionFactory() as session:
            repository = ParentChunkRepository(session)
            parent_chunks = await repository.list_by_ids(parent_ids)

        # 5.按照子块召回顺序组装父文档

        # 5.1.先组装dict[parent_id, parent_chunk]
        parent_chunk_map = {
            str(parent.id): parent
            for parent in parent_chunks
        }
        # 5.2.按照召回的parent_ids顺序遍历，再到dict中拿到parent
        return [
            parent_chunk_map[parent_id]  # 推导式的结果
            for parent_id in parent_ids  # 推导式数据来源
            if parent_id in parent_chunk_map
        ]
