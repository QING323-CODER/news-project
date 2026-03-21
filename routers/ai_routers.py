import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import and_, desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from db_conf import get_db, get_json_cache, set_cache
from models.news_model import News
from schemas.ai_schema import (
    AIChatRequest,
    AIChatResponse,
    AIIndexRequest,
    AIIndexResponse,
    AISource,
    AISummaryResponse,
)
from utils.response import success_response

router = APIRouter(prefix="/api/ai", tags=["ai"])


def _normalize_question(q: str) -> str:
    q = q.strip()
    q = re.sub(r"\s+", " ", q)
    return q


def _openai_url(base_url: str, path: str) -> str:
    b = (base_url or "").rstrip("/")
    p = path if path.startswith("/") else "/" + path
    if b.endswith("/v1"):
        return b + p
    return b + "/v1" + p


def _extract_keywords(q: str) -> list[str]:
    q = _normalize_question(q)
    tokens = re.findall(r"[A-Za-z0-9_]{2,}|[\u4e00-\u9fff]{2,}", q)
    uniq: list[str] = []
    for t in tokens:
        t = t.strip()
        if not t or t in uniq:
            continue
        uniq.append(t)
        if len(uniq) >= 8:
            break
    if not uniq and q:
        uniq = [q[:20]]
    return uniq


def _extract_year_range(q: str) -> tuple[datetime | None, datetime | None]:
    m = re.search(r"(19|20)\d{2}", q)
    if not m:
        return (None, None)
    year = int(m.group(0))
    try:
        start = datetime(year, 1, 1)
        end = datetime(year + 1, 1, 1)
        return (start, end)
    except Exception:
        return (None, None)


def _extract_ngrams(q: str) -> list[str]:
    q = _normalize_question(q)
    chars = re.findall(r"[\u4e00-\u9fff]", q)
    stop = {
        "今天",
        "新闻",
        "资讯",
        "怎么",
        "如何",
        "为什么",
        "什么",
        "一下",
        "帮我",
        "关于",
        "有关",
        "以及",
        "是否",
        "可以",
        "这个",
        "那个",
        "哪些",
        "哪些",
        "最近",
        "近",
        "年",
        "月",
        "日",
    }
    uniq: list[str] = []
    for i in range(max(0, len(chars) - 1)):
        bg = chars[i] + chars[i + 1]
        if bg in stop or bg in uniq:
            continue
        uniq.append(bg)
        if len(uniq) >= 12:
            break
    return uniq


def _dedupe_tokens(tokens: list[str]) -> list[str]:
    uniq: list[str] = []
    for t in tokens:
        t = (t or "").strip()
        if not t or t in uniq:
            continue
        uniq.append(t)
    return uniq


async def _retrieve_news(db: AsyncSession, question: str, top_k: int) -> list[News]:
    q = _normalize_question(question)
    tokens = _dedupe_tokens(_extract_keywords(q) + _extract_ngrams(q))
    start, end = _extract_year_range(q)

    conditions = []
    for kw in tokens[:20]:
        like = f"%{kw}%"
        conditions.append(News.title.like(like))
        conditions.append(News.description.like(like))
        conditions.append(News.content.like(like))

    where_parts = []
    if start and end:
        where_parts.append(and_(News.publish_time >= start, News.publish_time < end))
    if conditions:
        where_parts.append(or_(*conditions))

    where_clause = and_(*where_parts) if where_parts else True

    stmt = (
        select(News)
        .where(where_clause)
        .order_by(desc(News.publish_time), desc(News.views))
        .limit(200)
    )
    result = await db.execute(stmt)
    candidates = result.scalars().all()

    if not candidates:
        stmt = select(News).order_by(desc(News.publish_time), desc(News.views)).limit(top_k)
        result = await db.execute(stmt)
        return result.scalars().all()

    def score(n: News) -> tuple[int, datetime, int]:
        title = n.title or ""
        desc_text = n.description or ""
        content = n.content or ""
        base = f"{title}\n{desc_text}\n{content}"
        s = 0
        for t in tokens[:20]:
            if not t:
                continue
            s += base.count(t)
            s += 2 * title.count(t)
        pt = n.publish_time if isinstance(n.publish_time, datetime) else datetime.min
        return (s, pt, int(n.views or 0))

    ranked = sorted(candidates, key=score, reverse=True)
    return ranked[:top_k]


def _safe_json_loads(text: str) -> dict[str, Any] | None:
    t = (text or "").strip()
    if not t:
        return None
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", t)
        t = re.sub(r"\s*```$", "", t).strip()
    m = re.search(r"\{[\s\S]*\}", t)
    if m:
        t = m.group(0)
    try:
        obj = json.loads(t)
        if isinstance(obj, dict):
            return obj
    except Exception:
        return None
    return None


def _local_summary(title: str, description: str | None, content: str) -> tuple[str, list[str], list[str]]:
    base = (description or "").strip()
    if not base:
        base = re.sub(r"\s+", " ", (content or "").strip())
    summary = (base[:120] + "…") if len(base) > 120 else base
    if not summary:
        summary = (title or "").strip()[:120]

    text = (content or "").strip()
    parts = re.split(r"[。！？!?]\s*|\n+", text)
    key_points = [p.strip() for p in parts if p and p.strip()]
    key_points = key_points[:5]
    if not key_points and summary:
        key_points = [summary]

    keywords = _dedupe_tokens(_extract_keywords(f"{title} {description or ''}") + _extract_ngrams(f"{title}{description or ''}"))
    keywords = keywords[:8]
    return summary, key_points, keywords


def _llm_summary(title: str, description: str | None, content: str) -> tuple[str, list[str], list[str]] | None:
    model = os.getenv("LLM_MODEL", "deepseek-chat")
    system = "你是一个新闻摘要助手。请严格按用户要求输出 JSON，不要输出多余文本。"
    user = (
        "请根据下面新闻生成：\n"
        "1) summary：不超过120字中文摘要\n"
        "2) keyPoints：3-5条要点（短句）\n"
        "3) keywords：5-8个关键词\n\n"
        "只输出 JSON，格式如下：\n"
        "{\"summary\":\"...\",\"keyPoints\":[\"...\"],\"keywords\":[\"...\"]}\n\n"
        f"标题：{(title or '').strip()}\n"
        f"摘要：{(description or '').strip()}\n"
        f"正文：{(content or '').strip()[:6000]}"
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.2,
        "stream": False,
    }
    data = _llm_request(payload)
    text = (
        data.get("choices", [{}])[0]
        .get("message", {})
        .get("content", "")
        .strip()
    )
    obj = _safe_json_loads(text)
    if not obj:
        return None
    summary = str(obj.get("summary") or "").strip()
    key_points = obj.get("keyPoints") or obj.get("key_points") or []
    keywords = obj.get("keywords") or []
    if not isinstance(key_points, list) or not isinstance(keywords, list):
        return None
    key_points_out = [str(x).strip() for x in key_points if str(x).strip()][:5]
    keywords_out = [str(x).strip() for x in keywords if str(x).strip()][:8]
    if not summary:
        return None
    if not key_points_out:
        key_points_out = [summary]
    return summary[:140], key_points_out, keywords_out


def _split_into_chunks(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    t = (text or "").strip()
    if not t:
        return []
    if chunk_overlap >= chunk_size:
        chunk_overlap = 0
    step = max(1, chunk_size - chunk_overlap)
    chunks: list[str] = []
    for start in range(0, len(t), step):
        chunk = t[start : start + chunk_size].strip()
        if chunk:
            chunks.append(chunk)
        if start + chunk_size >= len(t):
            break
    return chunks


def _milvus_enabled() -> bool:
    host = os.getenv("MILVUS_HOST")
    port = os.getenv("MILVUS_PORT")
    return bool(host and port)


def _milvus_import():
    from pymilvus import (
        Collection,
        CollectionSchema,
        DataType,
        FieldSchema,
        connections,
        utility,
    )

    return Collection, CollectionSchema, DataType, FieldSchema, connections, utility


def _milvus_connect():
    Collection, CollectionSchema, DataType, FieldSchema, connections, utility = _milvus_import()
    host = os.getenv("MILVUS_HOST", "localhost")
    port = os.getenv("MILVUS_PORT", "19530")
    alias = os.getenv("MILVUS_ALIAS", "default")
    connections.connect(alias=alias, host=host, port=port)
    return Collection, CollectionSchema, DataType, FieldSchema, utility, alias


def _milvus_collection_name() -> str:
    return os.getenv("MILVUS_COLLECTION", "news_chunks")


def _milvus_ensure_collection(dim: int, recreate: bool = False):
    Collection, CollectionSchema, DataType, FieldSchema, utility, alias = _milvus_connect()
    name = _milvus_collection_name()

    if utility.has_collection(name):
        if recreate:
            utility.drop_collection(name)
        else:
            col = Collection(name, using=alias)
            col.load()
            return col

    fields = [
        FieldSchema(name="pk", dtype=DataType.INT64, is_primary=True, auto_id=True),
        FieldSchema(name="news_id", dtype=DataType.INT64),
        FieldSchema(name="chunk_id", dtype=DataType.INT64),
        FieldSchema(name="title", dtype=DataType.VARCHAR, max_length=512),
        FieldSchema(name="author", dtype=DataType.VARCHAR, max_length=128),
        FieldSchema(name="publish_ts", dtype=DataType.INT64),
        FieldSchema(name="category_id", dtype=DataType.INT64),
        FieldSchema(name="description", dtype=DataType.VARCHAR, max_length=1024),
        FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=4096),
        FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=dim),
    ]
    schema = CollectionSchema(fields, description="news chunks embeddings")
    col = Collection(name=name, schema=schema, using=alias)

    index_params = {
        "metric_type": "COSINE",
        "index_type": os.getenv("MILVUS_INDEX_TYPE", "HNSW"),
        "params": {"M": 16, "efConstruction": 200},
    }
    col.create_index(field_name="embedding", index_params=index_params)
    col.load()
    return col


def _embedding_model() -> str:
    return os.getenv("EMBEDDING_MODEL", "deepseek-embedding")


def _embedding_key() -> str | None:
    return os.getenv("EMBEDDING_API_KEY") or os.getenv("LLM_API_KEY") or os.getenv("DEEPSEEK_API_KEY")


def _embed_texts(texts: list[str]) -> list[list[float]]:
    api_key = _embedding_key()
    if not api_key:
        raise RuntimeError("EMBEDDING_API_KEY not configured")

    base_url = os.getenv("EMBEDDING_BASE_URL") or os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
    url = _openai_url(base_url, "/embeddings")
    payload = {
        "model": _embedding_model(),
        "input": texts,
    }

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url=url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            j = json.loads(raw)
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8")
        except Exception:
            detail = ""
        detail = (detail or "").strip()
        if len(detail) > 800:
            detail = detail[:800]
        msg = f"Embeddings HTTP {e.code} url={url}"
        if detail:
            msg = msg + f" body={detail}"
        raise RuntimeError(msg) from e

    items = j.get("data") or []
    embeddings: list[list[float]] = []
    for it in items:
        emb = it.get("embedding")
        if isinstance(emb, list) and emb:
            embeddings.append([float(x) for x in emb])
    if len(embeddings) != len(texts):
        raise RuntimeError("embedding response mismatch")
    return embeddings


async def _vector_retrieve(db: AsyncSession, question: str, top_k: int) -> list[dict]:
    if not _milvus_enabled():
        return []
    try:
        Collection, CollectionSchema, DataType, FieldSchema, utility, alias = _milvus_connect()
        name = _milvus_collection_name()
        if not utility.has_collection(name):
            return []
        col = Collection(name, using=alias)
        col.load()
    except Exception:
        return []

    try:
        q_emb = _embed_texts([question])[0]
    except Exception:
        return []

    search_params = {"metric_type": "COSINE", "params": {"ef": 128}}
    try:
        res = col.search(
            data=[q_emb],
            anns_field="embedding",
            param=search_params,
            limit=min(50, max(10, top_k * 5)),
            output_fields=[
                "news_id",
                "chunk_id",
                "title",
                "author",
                "publish_ts",
                "category_id",
                "description",
                "content",
            ],
        )
    except Exception:
        return []

    hits = res[0] if res else []
    ranked: list[dict] = []
    for h in hits:
        entity = getattr(h, "entity", None)
        if isinstance(entity, dict):
            f = entity
        else:
            f = getattr(h, "fields", {}) or {}
        ranked.append(
            {
                "score": float(getattr(h, "distance", 0.0)),
                "news_id": int(f.get("news_id") or 0),
                "chunk_id": int(f.get("chunk_id") or 0),
                "title": f.get("title") or "",
                "author": f.get("author") or None,
                "publish_ts": int(f.get("publish_ts") or 0),
                "category_id": int(f.get("category_id") or 0),
                "description": f.get("description") or None,
                "content": f.get("content") or "",
            }
        )

    seen: set[int] = set()
    uniq: list[dict] = []
    for r in ranked:
        nid = r["news_id"]
        if not nid or nid in seen:
            continue
        seen.add(nid)
        uniq.append(r)
        if len(uniq) >= top_k:
            break

    if not uniq:
        return []

    ids = [u["news_id"] for u in uniq]
    stmt = select(News).where(News.id.in_(ids))
    result = await db.execute(stmt)
    rows = result.scalars().all()
    by_id = {n.id: n for n in rows}

    out: list[dict] = []
    for u in uniq:
        n = by_id.get(u["news_id"])
        if not n:
            continue
        publish_time = None
        if isinstance(n.publish_time, datetime):
            publish_time = n.publish_time.isoformat(sep=" ", timespec="seconds")
        out.append(
            {
                "id": n.id,
                "title": n.title,
                "publishTime": publish_time,
                "author": n.author,
                "description": n.description,
                "content": u["content"] or n.content,
            }
        )
    return out


def _build_context(sources: list[dict]) -> str:
    parts: list[str] = []
    for i, s in enumerate(sources, start=1):
        title = s.get("title") or ""
        publish_time = s.get("publishTime") or ""
        author = s.get("author") or ""
        description = s.get("description") or ""
        content = s.get("content") or ""
        excerpt = content[:800]
        parts.append(
            f"[{i}] 标题：{title}\n时间：{publish_time}\n作者：{author}\n摘要：{description}\n内容摘录：{excerpt}"
        )
    return "\n\n".join(parts)


def _llm_request(payload: dict) -> dict:
    base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
    url = _openai_url(base_url, "/chat/completions")
    api_key = os.getenv("LLM_API_KEY") or os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError("LLM_API_KEY not configured")

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url=url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw)
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8")
        except Exception:
            detail = str(e)
        raise RuntimeError(detail) from e


def _llm_answer(question: str, sources: list[dict], history: list[dict]) -> str:
    model = os.getenv("LLM_MODEL", "deepseek-chat")
    system = (
        "你是一个新闻洞察与问答助手。你只能基于给定的【新闻素材】回答用户问题。"
        "回答要求：\n"
        "1) 如果素材不足以回答，明确说明无法确认，并建议用户缩小时间范围或换个问法。\n"
        "2) 需要引用素材时，用 [1] [2] 这样的编号标注来源。\n"
        "3) 输出使用简洁的中文，优先给结论，再给要点。"
    )
    context = _build_context(sources)
    user_prompt = f"【新闻素材】\n{context}\n\n【用户问题】\n{question}"

    messages: list[dict] = [{"role": "system", "content": system}]
    for m in history[-12:]:
        role = m.get("role")
        content = (m.get("content") or "").strip()
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content[:1500]})
    messages.append({"role": "user", "content": user_prompt})

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "stream": False,
    }

    try:
        data = _llm_request(payload)
        content = (
            data.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
            .strip()
        )
        if content:
            return content
        raise RuntimeError("empty response")
    except Exception:
        if not sources:
            return "我暂时没有检索到相关新闻素材，无法可靠回答。你可以补充关键词或限定时间范围（例如“近7天”）。"
        lines = ["根据检索到的新闻素材，我整理了要点："]
        for i, s in enumerate(sources[:5], start=1):
            title = s.get("title") or ""
            publish_time = s.get("publishTime") or ""
            lines.append(f"- [{i}] {title}（{publish_time}）")
        lines.append("如果你希望我进行更精确的问答，请配置 LLM_API_KEY（或 DEEPSEEK_API_KEY）以启用大模型生成。")
        return "\n".join(lines)


@router.post("/chat", response_model=None)
async def chat(req: AIChatRequest, db: AsyncSession = Depends(get_db)):
    question = _normalize_question(req.question)
    if not question:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="问题不能为空")

    cache_key = "ai:chat:" + hashlib.sha256(
        f"{question}|k={req.top_k}".encode("utf-8")
    ).hexdigest()
    cached = await get_json_cache(cache_key)
    if isinstance(cached, dict) and "answer" in cached and "sources" in cached:
        return success_response(
            message="ok",
            data=AIChatResponse.model_validate({**cached, "cached": True}).model_dump(
                mode="json", by_alias=True
            ),
        )

    sources = await _vector_retrieve(db, question, req.top_k)
    if not sources:
        rows = await _retrieve_news(db, question, req.top_k)
        sources = []
        for n in rows:
            publish_time = None
            if isinstance(n.publish_time, datetime):
                publish_time = n.publish_time.isoformat(sep=" ", timespec="seconds")
            sources.append(
                {
                    "id": n.id,
                    "title": n.title,
                    "publishTime": publish_time,
                    "author": n.author,
                    "description": n.description,
                    "content": n.content,
                }
            )

    response_sources: list[AISource] = []
    for s in sources:
        response_sources.append(
            AISource(
                id=int(s.get("id") or 0),
                title=str(s.get("title") or ""),
                publishTime=s.get("publishTime"),
                author=s.get("author"),
            )
        )

    answer = _llm_answer(
        question=question, sources=sources, history=[m.model_dump() for m in req.history]
    )

    payload = {
        "answer": answer,
        "sources": [s.model_dump(mode="json", by_alias=True) for s in response_sources],
        "cached": False,
    }
    await set_cache(cache_key, payload, expire=int(os.getenv("AI_CACHE_TTL", "300")))

    return success_response(
        message="ok",
        data=AIChatResponse.model_validate(payload).model_dump(mode="json", by_alias=True),
    )


@router.post("/index", response_model=None)
async def index_news(
    req: AIIndexRequest,
    db: AsyncSession = Depends(get_db),
    x_index_token: str | None = Header(default=None, alias="X-Index-Token"),
):
    required = os.getenv("AI_INDEX_TOKEN")
    if required and x_index_token != required:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")

    if not _milvus_enabled():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Milvus未配置")

    if not _embedding_key():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Embedding API Key未配置")

    stmt = select(News).order_by(desc(News.publish_time), desc(News.views)).limit(req.limit)
    if req.category_id is not None:
        stmt = select(News).where(News.category_id == req.category_id).order_by(
            desc(News.publish_time), desc(News.views)
        ).limit(req.limit)
    result = await db.execute(stmt)
    rows = result.scalars().all()

    chunks: list[dict] = []
    for n in rows:
        base_text = (n.content or "").strip()
        if not base_text:
            continue
        publish_ts = 0
        if isinstance(n.publish_time, datetime):
            publish_ts = int(n.publish_time.timestamp())
        parts = _split_into_chunks(base_text, req.chunk_size, req.chunk_overlap)
        for idx, part in enumerate(parts):
            chunks.append(
                {
                    "news_id": int(n.id),
                    "chunk_id": int(idx),
                    "title": (n.title or "")[:512],
                    "author": (n.author or "")[:128],
                    "publish_ts": int(publish_ts),
                    "category_id": int(n.category_id),
                    "description": (n.description or "")[:1024],
                    "content": part[:4096],
                }
            )

    if not chunks:
        return success_response(
            message="ok",
            data=AIIndexResponse(milvus_enabled=True, news_count=len(rows), chunk_count=0).model_dump(
                mode="json", by_alias=True
            ),
        )

    batch_size = int(os.getenv("EMBEDDING_BATCH_SIZE", "32"))
    first_emb = _embed_texts([chunks[0]["content"]])[0]
    dim = len(first_emb)
    col = _milvus_ensure_collection(dim=dim, recreate=req.recreate)

    total = 0
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        texts = [b["content"] for b in batch]
        embs = _embed_texts(texts)
        entities = [
            [b["news_id"] for b in batch],
            [b["chunk_id"] for b in batch],
            [b["title"] for b in batch],
            [b["author"] for b in batch],
            [b["publish_ts"] for b in batch],
            [b["category_id"] for b in batch],
            [b["description"] for b in batch],
            [b["content"] for b in batch],
            embs,
        ]
        col.insert(entities)
        total += len(batch)

    col.flush()

    return success_response(
        message="ok",
        data=AIIndexResponse(
            milvus_enabled=True, news_count=len(rows), chunk_count=total
        ).model_dump(mode="json", by_alias=True),
    )


@router.get("/summary", response_model=None)
async def summary(
    news_id: int = Query(..., alias="newsId", ge=1),
    db: AsyncSession = Depends(get_db),
):
    cache_key = f"ai:summary:{news_id}"
    cached = await get_json_cache(cache_key)
    if isinstance(cached, dict) and "summary" in cached and "keyPoints" in cached and "keywords" in cached:
        payload = {**cached, "cached": True}
        return success_response(
            message="ok",
            data=AISummaryResponse.model_validate(payload).model_dump(mode="json", by_alias=True),
        )

    stmt = select(News).where(News.id == news_id)
    result = await db.execute(stmt)
    n = result.scalar_one_or_none()
    if not n:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="新闻不存在")

    title = (n.title or "").strip()
    description = (n.description or None)
    content = (n.content or "").strip()

    out = None
    if os.getenv("LLM_API_KEY") or os.getenv("DEEPSEEK_API_KEY"):
        try:
            out = _llm_summary(title=title, description=description, content=content)
        except Exception:
            out = None

    if out is None:
        summary_text, key_points, keywords = _local_summary(title=title, description=description, content=content)
    else:
        summary_text, key_points, keywords = out

    payload = {
        "summary": summary_text,
        "keyPoints": key_points,
        "keywords": keywords,
        "cached": False,
    }
    await set_cache(cache_key, payload, expire=int(os.getenv("AI_SUMMARY_CACHE_TTL", "86400")))

    return success_response(
        message="ok",
        data=AISummaryResponse.model_validate(payload).model_dump(mode="json", by_alias=True),
    )
