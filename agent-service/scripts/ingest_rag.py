"""RAG 知识库构建脚本。

流程（对应 notebooks/day09/01.rag_pipeline.ipynb）：
    1. 初始化 EmbeddingModel（本地 Ollama qwen3-embedding:0.6b）
    2. 初始化 Milvus VectorStore（集合不存在会自动建）
    3. 初始化 RAGPipeline
    4. 通过 ProductService.list_products() 查询全部产品
    5. 逐个产品调用 Pipeline 完成解析 → 优化 → 切分 → 双写（Milvus 子块 / PG 父块）

用法：
    .venv\\Scripts\\python.exe scripts\\ingest_rag.py        # 全部产品
    .venv\\Scripts\\python.exe scripts\\ingest_rag.py 4 7    # 只重跑指定 product_id
"""

import asyncio
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from langchain_milvus import BM25BuiltInFunction, Milvus
from langchain_ollama import OllamaEmbeddings

from app.core.config import settings
from app.core.logging import get_logger
from app.infra.database import AsyncSessionFactory, close_database
from app.modules.product.models import Product
from app.modules.product.service import ProductService
from app.rag.pipeline import RAGPipeline

logger = get_logger(__name__)


def create_embedding_model() -> OllamaEmbeddings:
    """1.初始化向量模型（必须和线上检索用的模型/维度一致）"""
    return OllamaEmbeddings(
        model="qwen3-embedding:0.6b",
        dimensions=1024,
    )


def create_vector_store(embeddings: OllamaEmbeddings) -> Milvus:
    """2.初始化 VectorStore。

    dense 走 qwen3-embedding，sparse 走 Milvus 内置 BM25（中文分词），
    两路混合检索。集合不存在时由 langchain_milvus 自动创建。
    """
    return Milvus(
        embedding_function=embeddings,
        collection_name="insurance_collection",
        builtin_function=BM25BuiltInFunction(analyzer_params={"type": "chinese"}),
        vector_field=["dense", "sparse"],
        connection_args={"uri": settings.rag.milvus_url},
        auto_id=True,
    )


async def list_all_products() -> list[Product]:
    """4.通过 Service 层查询全部产品（不直接用 Repository）。"""
    async with AsyncSessionFactory() as session:
        service = ProductService(session)
        return await service.list_products()


async def main() -> None:
    started = time.time()

    # 1.初始化 EmbeddingModel
    embeddings = create_embedding_model()
    # 2.初始化 Milvus VectorStore
    vector_store = create_vector_store(embeddings)
    # 3.初始化 Pipeline
    pipeline = RAGPipeline(vector_store)

    failed: list[tuple[int, str, str]] = []

    try:
        # 4.查询全部产品（可用命令行参数只跑指定 product_id）
        products = await list_all_products()
        only = {int(x) for x in sys.argv[1:] if x.isdigit()}
        if only:
            products = [p for p in products if p.id in only]
            logger.info("只处理指定产品", ids=sorted(only), found=len(products))
        logger.info("开始构建RAG知识库", product_count=len(products))

        # 5.逐个产品构建
        for index, product in enumerate(products, start=1):
            logger.info(
                "开始处理保险产品",
                progress=f"{index}/{len(products)}",
                product_id=product.id,
                product_name=product.name,
            )
            t0 = time.time()
            try:
                await pipeline.ingest(product)
            except Exception as exc:
                # 单个产品失败不中断整批，最后统一汇总
                logger.exception(
                    "产品灌库失败",
                    product_id=product.id,
                    product_name=product.name,
                )
                failed.append((product.id, product.name, str(exc)[:200]))
                continue

            logger.info(
                "产品处理完成",
                progress=f"{index}/{len(products)}",
                product_id=product.id,
                elapsed=f"{time.time() - t0:.1f}s",
            )

        logger.info(
            "RAG知识库构建完成",
            product_count=len(products),
            failed_count=len(failed),
            elapsed=f"{time.time() - started:.1f}s",
        )

        if failed:
            logger.warning("以下产品灌库失败，可单独重跑", failed=failed)

    finally:
        pipeline.close()
        vector_store.client.close()
        await close_database()


if __name__ == "__main__":
    # Windows 上 psycopg 需要 Selector 事件循环
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
