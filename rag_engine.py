"""RAG 检索引擎 — 基于 ChromaDB 内存存储的知识库向量检索"""

from __future__ import annotations

import logging
import math
import re
from typing import Any, TypedDict

import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
from chromadb.config import Settings

from it_support_data import KB_ARTICLES, KBArticle

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%SZ",
)
logger = logging.getLogger(__name__)

# 分词正则：分别匹配英文数字词和中文片段
_ASCII_TOKEN = re.compile(r"[a-z0-9]+")
_CJK_TOKEN = re.compile(r"[\u4e00-\u9fff]+")

COLLECTION_NAME = "it_knowledge_base"
DEFAULT_TOP_K = 3


class SearchResult(TypedDict):
    """检索结果结构"""

    id: str
    title: str
    solution: str
    source: str
    score: float


class TfidfEmbeddingFunction(EmbeddingFunction[Documents]):
    """基于 TF-IDF 的轻量嵌入函数，无需外部模型即可做向量检索"""

    def __init__(self) -> None:
        self._vocabulary: dict[str, int] = {}
        self._idf: dict[str, float] = {}
        self._dim: int = 0
        self._fitted: bool = False

    def fit(self, documents: list[str]) -> None:
        """根据语料库构建词表与 IDF 权重"""
        doc_count = len(documents)
        if doc_count == 0:
            raise ValueError("语料库为空，无法构建词表")

        doc_freq: dict[str, int] = {}
        for doc in documents:
            tokens = set(_tokenize(doc))
            for token in tokens:
                doc_freq[token] = doc_freq.get(token, 0) + 1

        sorted_vocab = sorted(doc_freq.keys())
        self._vocabulary = {token: idx for idx, token in enumerate(sorted_vocab)}
        self._dim = len(sorted_vocab)
        self._idf = {
            token: math.log((1 + doc_count) / (1 + freq)) + 1.0
            for token, freq in doc_freq.items()
        }
        self._fitted = True
        logger.info("TF-IDF 词表构建完成: vocab_size=%d", self._dim)

    def __call__(self, input: Documents) -> Embeddings:
        """将文本列表转换为归一化 TF-IDF 向量"""
        if not self._fitted:
            raise RuntimeError("嵌入函数尚未 fit，请先调用 fit()")

        embeddings: Embeddings = []
        for text in input:
            vector = self._text_to_vector(text)
            embeddings.append(vector)
        return embeddings

    def _text_to_vector(self, text: str) -> list[float]:
        """单条文本 → 归一化 TF-IDF 向量"""
        tokens = _tokenize(text)
        if not tokens:
            return [0.0] * self._dim

        term_freq: dict[str, int] = {}
        for token in tokens:
            term_freq[token] = term_freq.get(token, 0) + 1

        vector = [0.0] * self._dim
        for token, freq in term_freq.items():
            idx = self._vocabulary.get(token)
            if idx is not None:
                vector[idx] = freq * self._idf[token]

        # L2 归一化，使距离度量更稳定
        norm = math.sqrt(sum(v * v for v in vector))
        if norm > 0:
            vector = [v / norm for v in vector]
        return vector


def _tokenize(text: str) -> list[str]:
    """将文本切分为 token 列表，中文同时保留词组与单字以提升召回"""
    text_lower = text.lower()
    tokens: list[str] = []

    for match in _ASCII_TOKEN.finditer(text_lower):
        tokens.append(match.group())

    for match in _CJK_TOKEN.finditer(text_lower):
        phrase = match.group()
        tokens.append(phrase)
        tokens.extend(list(phrase))

    return tokens


def _article_to_document(article: KBArticle) -> str:
    """将知识库文章转为可索引的文档文本"""
    keywords = " ".join(article["keywords"])
    return f"{article['title']}\n关键词: {keywords}\n{article['solution']}"


def _distance_to_score(distance: float) -> float:
    """将 ChromaDB 返回的 L2 距离转换为相似度分数 (0~1)"""
    return round(1.0 / (1.0 + distance), 4)


class RAGEngine:
    """基于 ChromaDB 内存存储的 RAG 检索引擎"""

    def __init__(self) -> None:
        self._client: chromadb.ClientAPI | None = None
        self._collection: chromadb.Collection | None = None
        self._embedding_fn: TfidfEmbeddingFunction | None = None
        self._initialized: bool = False

    def initialize(self) -> None:
        """加载知识库并写入 ChromaDB 内存集合"""
        if self._initialized:
            logger.info("RAG 引擎已初始化，跳过重复加载")
            return

        try:
            logger.info("开始初始化 RAG 引擎，文档数=%d", len(KB_ARTICLES))

            if not KB_ARTICLES:
                raise ValueError("知识库文档为空")

            documents = [_article_to_document(article) for article in KB_ARTICLES]
            ids = [article["id"] for article in KB_ARTICLES]
            metadatas: list[dict[str, str]] = [
                {
                    "title": article["title"],
                    "solution": article["solution"],
                    "source": article["source"],
                }
                for article in KB_ARTICLES
            ]

            self._embedding_fn = TfidfEmbeddingFunction()
            self._embedding_fn.fit(documents)

            # 使用 ChromaDB 内存客户端（EphemeralClient），无需持久化
            self._client = chromadb.EphemeralClient(
                settings=Settings(anonymized_telemetry=False),
            )
            self._collection = self._client.get_or_create_collection(
                name=COLLECTION_NAME,
                embedding_function=self._embedding_fn,
                metadata={"description": "IT 支持知识库"},
            )

            self._collection.add(
                ids=ids,
                documents=documents,
                metadatas=metadatas,
            )

            self._initialized = True
            logger.info("RAG 引擎初始化完成: collection=%s", COLLECTION_NAME)

        except Exception:
            logger.exception("RAG 引擎初始化失败")
            raise

    def search(self, query: str, top_k: int = DEFAULT_TOP_K) -> list[SearchResult]:
        """检索与查询最相关的 Top-K 知识库文档

        Args:
            query: 用户查询文本
            top_k: 返回文档数量，默认 3

        Returns:
            按相似度降序排列的文档列表
        """
        try:
            if not self._initialized:
                self.initialize()

            query_text = query.strip()
            if not query_text:
                logger.warning("检索查询为空")
                return []

            if self._collection is None:
                raise RuntimeError("ChromaDB 集合未就绪")

            effective_top_k = min(max(top_k, 1), len(KB_ARTICLES))
            logger.info("执行 RAG 检索: query=%s, top_k=%d", query_text, effective_top_k)

            raw_results: dict[str, Any] = self._collection.query(
                query_texts=[query_text],
                n_results=effective_top_k,
                include=["metadatas", "distances"],
            )

            results: list[SearchResult] = []
            ids = raw_results.get("ids", [[]])[0]
            metadatas = raw_results.get("metadatas", [[]])[0]
            distances = raw_results.get("distances", [[]])[0]

            for doc_id, metadata, distance in zip(ids, metadatas, distances):
                if metadata is None:
                    continue
                results.append(
                    SearchResult(
                        id=doc_id,
                        title=str(metadata.get("title", "")),
                        solution=str(metadata.get("solution", "")),
                        source=str(metadata.get("source", "")),
                        score=_distance_to_score(float(distance)),
                    )
                )

            logger.info("RAG 检索完成: query=%s, hits=%d", query_text, len(results))
            return results

        except Exception:
            logger.exception("RAG 检索失败: query=%s", query)
            raise


# 模块级单例，便于直接调用
_engine = RAGEngine()


def search(query: str, top_k: int = DEFAULT_TOP_K) -> list[SearchResult]:
    """模块级检索入口，返回 Top-K 相关文档"""
    return _engine.search(query=query, top_k=top_k)


if __name__ == "__main__":
    import json

    logger.info("RAG 引擎自测开始")
    test_queries = ["VPN连接失败", "邮箱密码重置", "打印机卡纸"]

    for q in test_queries:
        hits = search(q)
        print(f"\n=== 查询: {q} ===")
        print(json.dumps(hits, ensure_ascii=False, indent=2))
