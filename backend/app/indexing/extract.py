"""Извлечение текста из документов с сохранением номеров страниц и заголовков разделов."""
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path


@dataclass
class Segment:
    text: str
    page: int | None = None
    section: str | None = None


HEADING = re.compile(r'^((Тема|Раздел|Глава|Семинар|Лекция)\s+\d+[.:]?\s*.{0,150}|\d+(\.\d+){0,2}\.?\s+[А-ЯЁA-Z].{2,120})$')


def _split_sections(text: str, page: int | None, current: str | None) -> tuple[list[Segment], str | None]:
    """Делит текст страницы на сегменты по заголовкам; заголовок переносится на следующие страницы."""
    segments, buf = [], []
    for line in text.splitlines():
        s = ' '.join(line.split())
        if not s:
            buf.append('')
            continue
        if HEADING.match(s) and len(s) < 160:
            if any(b.strip() for b in buf):
                segments.append(Segment('\n'.join(buf).strip(), page, current))
            buf, current = [s], s.rstrip('.:')
        else:
            buf.append(s)
    if any(b.strip() for b in buf):
        segments.append(Segment('\n'.join(buf).strip(), page, current))
    return segments, current


def extract_pdf(path: Path) -> list[Segment]:
    from pypdf import PdfReader
    out, current = [], None
    for i, page in enumerate(PdfReader(str(path)).pages, start=1):
        segs, current = _split_sections(page.extract_text() or '', i, current)
        out.extend(segs)
    return out


def _docx_blocks(document):
    """Абзацы и таблицы тела документа в исходном порядке; строка таблицы – одна строка текста."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit('}', 1)[-1]
        if tag == 'p':
            p = Paragraph(child, document)
            style = p.style.name if p.style is not None else ''  # у абзацев без стиля в файле style равен None
            yield p.text.strip(), style.lower().startswith(('heading', 'заголовок'))
        elif tag == 'tbl':
            for row in Table(child, document).rows:
                cells = []
                for cell in row.cells:
                    text = ' '.join(cell.text.split())
                    if text and (not cells or cells[-1] != text):  # объединенные ячейки повторяются
                        cells.append(text)
                if cells:
                    yield ' | '.join(cells), False


def extract_docx(path: Path) -> list[Segment]:
    import docx
    out, current, buf = [], None, []
    for t, is_heading in _docx_blocks(docx.Document(str(path))):
        if not t:
            continue
        if is_heading or HEADING.match(t):
            if buf:
                out.append(Segment('\n'.join(buf), None, current))
            buf, current = [t], t
        else:
            buf.append(t)
    if buf:
        out.append(Segment('\n'.join(buf), None, current))
    return out


class _HTMLText(HTMLParser):
    SKIP = {'script', 'style', 'noscript', 'svg'}
    BLOCK = {'p', 'div', 'li', 'br', 'tr', 'h1', 'h2', 'h3', 'h4', 'section', 'article', 'button', 'label'}

    def __init__(self):
        super().__init__()
        self.parts, self.skip, self.title = [], 0, None
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if tag == 'title':
            self._in_title = True
        if tag in self.BLOCK:
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag == 'title':
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title = (self.title or '') + data.strip()
        elif not self.skip:
            self.parts.append(data)


def extract_html(path: Path) -> list[Segment]:
    parser = _HTMLText()
    parser.feed(path.read_text(encoding='utf-8', errors='ignore'))
    lines = [' '.join(x.split()) for x in ''.join(parser.parts).splitlines()]
    text = '\n'.join(x for x in lines if x)
    return [Segment(text, None, parser.title)] if text else []


def extract_text(path: Path) -> list[Segment]:
    segs, _ = _split_sections(path.read_text(encoding='utf-8', errors='ignore'), None, None)
    return segs


EXTRACTORS = {'.pdf': extract_pdf, '.docx': extract_docx, '.html': extract_html, '.htm': extract_html,
              '.txt': extract_text, '.md': extract_text}


def extract(path: Path) -> list[Segment]:
    fn = EXTRACTORS.get(path.suffix.lower())
    if fn is None:
        raise ValueError(f'неподдерживаемый формат файла: {path.suffix}')
    return fn(path)
