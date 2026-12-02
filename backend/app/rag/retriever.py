"""Гибридный поиск фрагментов (решение ADR-004): векторный поиск по косинусной мере (pgvector, индекс HNSW)
и полнотекстовый поиск PostgreSQL (словарь russian) с объединением списков методом Reciprocal Rank Fusion."""
import re

from pgvector.sqlalchemy import Vector
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import Settings
from .prompt import Fragment

_WORDS = re.compile(r'[A-Za-zА-Яа-яЁё0-9]+')


def ts_query(question: str, limit: int = 30) -> str:
    """Строит запрос для to_tsquery: слова вопроса, объединенные через ИЛИ (|)."""
    words = [w.lower() for w in _WORDS.findall(question) if len(w) >= 2]
    seen, out = set(), []
    for w in words:
        if w not in seen:
            seen.add(w)
            out.append(w)
    return ' | '.join(out[:limit]) or 'qqqqqq'


def rrf(rankings: list[dict[int, int]], k: int = 60) -> dict[int, float]:
    """RRF(d) = sum по спискам r: 1 / (k + r(d)), где r(d) – позиция фрагмента в списке (с 1)."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for doc_id, pos in ranking.items():
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + pos)
    return scores


SQL = """
WITH vec AS (
    SELECT c.id, row_number() OVER (ORDER BY c.embedding <=> :qv) AS r
    FROM chunks c JOIN documents d ON d.id = c.document_id
    WHERE d.course_id = :course AND d.status = 'indexed'
    ORDER BY c.embedding <=> :qv LIMIT :n
), fts AS (
    SELECT c.id, row_number() OVER (ORDER BY ts_rank_cd(c.tsv, q) DESC) AS r
    FROM chunks c JOIN documents d ON d.id = c.document_id, to_tsquery('russian', :tsq) q
    WHERE d.course_id = :course AND d.status = 'indexed' AND c.tsv @@ q
    ORDER BY ts_rank_cd(c.tsv, q) DESC LIMIT :n
)
SELECT c.id, c.text, c.section, c.page, c.topic_id, d.title,
       1 - (c.embedding <=> :qv) AS sim, vec.r AS vr, fts.r AS fr
FROM chunks c JOIN documents d ON d.id = c.document_id
LEFT JOIN vec ON vec.id = c.id LEFT JOIN fts ON fts.id = c.id
WHERE vec.id IS NOT NULL OR fts.id IS NOT NULL
"""


async def candidates(session: AsyncSession, question: str, query_vec: list[float], course_id: int,
                     settings: Settings) -> list[Fragment]:
    """Все кандидаты обоих видов поиска с оценкой RRF, отсортированные по убыванию оценки."""
    stmt = text(SQL).bindparams(bindparam('qv', type_=Vector(settings.embed_dim)))
    rows = (await session.execute(stmt, {'qv': query_vec, 'course': course_id, 'n': settings.candidates,
                                         'tsq': ts_query(question)})).all()
    vec_rank = {r.id: r.vr for r in rows if r.vr is not None}
    fts_rank = {r.id: r.fr for r in rows if r.fr is not None}
    scores = rrf([vec_rank, fts_rank], settings.rrf_k)
    frags = [Fragment(chunk_id=r.id, document=r.title, section=r.section, page=r.page, text=r.text,
                      similarity=float(r.sim), score=scores[r.id], topic_id=r.topic_id, vec_rank=r.vr, fts_rank=r.fr)
             for r in rows]
    frags.sort(key=lambda f: f.score, reverse=True)
    return frags


async def search(session: AsyncSession, question: str, query_vec: list[float], course_id: int,
                 settings: Settings) -> list[Fragment]:
    """Отбор top_k фрагментов с наибольшей оценкой RRF, сходство которых с вопросом не ниже порога."""
    frags = await candidates(session, question, query_vec, course_id, settings)
    return [f for f in frags if f.similarity >= settings.min_similarity][:settings.top_k]
