"""Обработчик индексации (отдельный контейнер): извлечение текста, разбиение, эмбеддинги, запись в БД."""
import asyncio
import json
import logging
import time
from pathlib import Path

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..db import sessionmaker
from ..llm.adapter import get_adapter
from ..models import Chunk, DocStatus, Document, Topic
from . import chunker, extract

log = logging.getLogger('indexer')


async def index_document(session: AsyncSession, doc: Document, adapter, settings) -> int:
    """Индексирует один документ; возвращает число фрагментов."""
    started = time.monotonic()
    segments = extract.extract(Path(doc.file_path))
    drafts = chunker.split(segments, settings.chunk_size, settings.chunk_overlap)
    if not drafts:
        raise ValueError('в документе не найден текст')
    topics = (await session.execute(select(Topic).where(Topic.course_id == doc.course_id))).scalars().all()
    by_number = {t.number: t.id for t in topics}
    vectors = await adapter.embed([d.text for d in drafts], kind='doc')
    topic_vecs = {}
    if doc.topic_id is None and topics:
        tv = await adapter.embed([f'Тема {t.number}. {t.title}' for t in topics], kind='doc')
        topic_vecs = {t.number: v for t, v in zip(topics, tv, strict=True)}
    await session.execute(delete(Chunk).where(Chunk.document_id == doc.id))
    for d, vec in zip(drafts, vectors, strict=True):
        if doc.topic_id is not None:
            topic_id = doc.topic_id
        else:
            topic_id = by_number.get(chunker.nearest_topic(vec, topic_vecs, settings.topic_threshold))
        session.add(Chunk(document_id=doc.id, topic_id=topic_id, text=d.text, section=(d.section or '')[:500] or None,
                          page=d.page, embedding=vec))
    log.info(json.dumps({'event': 'indexed', 'document': doc.id, 'chunks': len(drafts),
                         'seconds': round(time.monotonic() - started, 2)}))
    return len(drafts)


async def process_next(settings=None, adapter=None) -> bool:
    """Берет из очереди один документ со статусом uploaded. Возвращает True, если документ был."""
    settings = settings or get_settings()
    adapter = adapter or get_adapter()
    async with sessionmaker()() as session:
        doc = (await session.execute(
            select(Document).where(Document.status == DocStatus.uploaded).order_by(Document.id)
            .limit(1).with_for_update(skip_locked=True))).scalar_one_or_none()
        if doc is None:
            return False
        doc.status = DocStatus.indexing
        await session.commit()
        try:
            await index_document(session, doc, adapter, settings)
            doc.status, doc.error = DocStatus.indexed, None
            doc.embed_model = 'fake' if settings.llm_provider == 'fake' else settings.model_uri(settings.embed_doc_model)
            await session.commit()
        except Exception as e:
            await session.rollback()
            await session.execute(update(Document).where(Document.id == doc.id)
                                  .values(status=DocStatus.error, error=str(e)[:1000]))
            await session.commit()
            log.exception('indexing failed')
        return True


async def run_forever(poll_seconds: float = 3.0) -> None:
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s %(message)s')
    log.info('worker started')
    while True:
        if not await process_next():
            await asyncio.sleep(poll_seconds)


if __name__ == '__main__':
    asyncio.run(run_forever())
