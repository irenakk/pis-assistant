"""Разбиение сегментов документа на фрагменты (langchain-text-splitters) и определение темы фрагмента."""
import math
from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter

from .extract import Segment


@dataclass
class ChunkDraft:
    text: str
    page: int | None
    section: str | None
    topic_number: int | None = None


def merge_small(segments: list[Segment], min_chars: int = 500) -> list[Segment]:
    """Объединяет короткие сегменты одной страницы с соседними.

    Пункты нумерованных списков («1. Astra Linux») похожи на заголовки разделов и без объединения
    превращаются в отдельные сегменты из нескольких слов, которые либо отбрасываются, либо дают
    фрагменты без контекста. Объединенный сегмент сохраняет раздел первого сегмента.
    """
    out: list[Segment] = []
    for seg in segments:
        prev = out[-1] if out else None
        if prev and prev.page == seg.page and (len(prev.text) < min_chars or len(seg.text) < min_chars):
            out[-1] = Segment(prev.text + '\n' + seg.text, prev.page, prev.section)
        else:
            out.append(seg)
    return out


def split(segments: list[Segment], size: int = 1200, overlap: int = 200) -> list[ChunkDraft]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap,
                                              separators=['\n\n', '\n', '. ', ' ', ''])
    out = []
    for seg in merge_small(segments, min_chars=min(500, size // 2)):
        for piece in splitter.split_text(seg.text):
            piece = piece.strip()
            if len(piece) >= 40:  # слишком короткие обрывки не несут смысла
                out.append(ChunkDraft(piece, seg.page, seg.section))
    return out


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def nearest_topic(vec: list[float], topic_vecs: dict[int, list[float]], threshold: float) -> int | None:
    """Номер темы с наибольшим косинусным сходством, если оно не ниже порога."""
    best, best_sim = None, threshold
    for number, tv in topic_vecs.items():
        sim = cosine(vec, tv)
        if sim >= best_sim:
            best, best_sim = number, sim
    return best
