"""Адаптер языковой модели.

Единственный компонент, обращающийся к внешней платформе. Скрывает особенности API,
ограничивает число одновременных генераций (квота платформы), выдерживает частоту
запросов эмбеддингов, повторяет запросы при временных сбоях и переключается на
резервную модель, если основная недоступна.
"""
import asyncio
import hashlib
import json
import logging
import math
import re
import time
from collections.abc import AsyncIterator

from ..config import Settings, get_settings

log = logging.getLogger('llm')


class RateLimiter:
    """Простой ограничитель частоты: не более rps запросов в секунду."""

    def __init__(self, rps: float):
        self.interval = 1.0 / rps if rps > 0 else 0.0
        self._lock = asyncio.Lock()
        self._next = 0.0

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            delay = self._next - now
            self._next = max(now, self._next) + self.interval
        if delay > 0:
            await asyncio.sleep(delay)


class ThinkFilter:
    """Скрывает рассуждения модели, переданные в начале текста ответа блоком <think>…</think>.

    Модели семейства Qwen3.6 по умолчанию рассуждают перед ответом. Если платформа передает
    рассуждения не отдельным полем, а в тексте ответа, студент не должен их видеть.
    """

    OPEN, CLOSE = '<think>', '</think>'

    def __init__(self):
        self.buf, self.state, self.hidden, self.lead = '', 'start', 0, False

    def feed(self, delta: str) -> str:
        if self.state == 'text':
            if self.lead:  # пропускаем пробелы и переводы строк после блока рассуждений
                delta = delta.lstrip()
                self.lead = not delta
            return delta
        self.buf += delta
        if self.state == 'start':
            head = self.buf.lstrip()
            if len(head) < len(self.OPEN) and self.OPEN.startswith(head):
                return ''  # пока неясно, начинается ли ответ с блока рассуждений
            if not head.startswith(self.OPEN):
                self.state, out, self.buf = 'text', self.buf, ''
                return out
            self.state, self.buf = 'think', head[len(self.OPEN):]
        end = self.buf.find(self.CLOSE)
        if end < 0:
            return ''
        self.hidden += end
        rest, self.buf, self.state, self.lead = self.buf[end + len(self.CLOSE):], '', 'text', True
        return self.feed(rest)

    def flush(self) -> str:
        if self.state == 'think':
            self.hidden += len(self.buf)
            self.buf = ''
        out, self.buf = self.buf, ''
        return out


def parse_json(text: str) -> dict:
    """Извлекает первый JSON-объект из ответа модели."""
    m = re.search(r'\{.*\}', text, re.S)
    if not m:
        raise ValueError('в ответе модели нет JSON')
    return json.loads(m.group(0))


class YandexAdapter:
    """Обращения к Yandex AI Studio через OpenAI-совместимый API и официальный клиент openai."""

    def __init__(self, settings: Settings):
        self.s = settings
        if settings.langfuse_public_key and settings.langfuse_secret_key:
            from langfuse.openai import AsyncOpenAI  # трассировка запросов в Langfuse
        else:
            from openai import AsyncOpenAI
        # x-data-logging-enabled: false – платформа не сохраняет запросы и ответы на своих серверах
        self.client = AsyncOpenAI(api_key=settings.yandex_api_key, base_url=settings.llm_base_url,
                                  project=settings.yandex_folder_id or None, max_retries=3, timeout=60,
                                  default_headers={'x-data-logging-enabled': 'false'})
        self._gen_sem = asyncio.Semaphore(settings.max_concurrent_generations)
        self._rate = RateLimiter(settings.embed_rps)
        self.chat_model = settings.model_uri(settings.chat_model)
        self.fallback_model = settings.model_uri(settings.fallback_model)
        self.last_generation: dict = {}

    def _options(self, model: str) -> dict:
        """Дополнительные параметры запроса; применяются только к основной модели."""
        opts = {}
        if model == self.chat_model:
            if self.s.chat_reasoning_effort:
                opts['reasoning_effort'] = self.s.chat_reasoning_effort
            if self.s.chat_extra_body:
                opts['extra_body'] = json.loads(self.s.chat_extra_body)
            if self.s.llm_stream_usage:
                opts['stream_options'] = {'include_usage': True}
        return opts

    async def embed(self, texts: list[str], kind: str = 'doc') -> list[list[float]]:
        model = self.s.model_uri(self.s.embed_doc_model if kind == 'doc' else self.s.embed_query_model)
        out = []
        for text in texts:  # платформа принимает одну строку на запрос
            await self._rate.wait()
            resp = await self.client.embeddings.create(model=model, input=text, encoding_format='float')
            vec = resp.data[0].embedding
            if len(vec) != self.s.embed_dim:
                raise RuntimeError(f'размерность эмбеддинга {len(vec)} не совпадает с EMBED_DIM={self.s.embed_dim}')
            out.append(vec)
        return out

    async def stream_chat(self, messages: list[dict], model: str | None = None, temperature: float | None = None,
                          max_tokens: int | None = None, info: dict | None = None) -> AsyncIterator[str]:
        """Потоковая генерация; в info (если передан) записываются модель и сведения о рассуждениях."""
        models = [model or self.chat_model]
        if model is None and self.fallback_model != self.chat_model:
            models.append(self.fallback_model)
        async with self._gen_sem:
            for i, m in enumerate(models):
                started, first, reasoning, think, usage, chars = time.monotonic(), None, 0, ThinkFilter(), None, 0
                try:
                    stream = await self.client.chat.completions.create(
                        model=m, messages=messages, stream=True, max_tokens=max_tokens or self.s.max_answer_tokens,
                        temperature=self.s.temperature if temperature is None else temperature, **self._options(m))
                    async for chunk in stream:
                        if getattr(chunk, 'usage', None):  # число токенов приходит в последнем фрагменте потока
                            usage = {'prompt_tokens': chunk.usage.prompt_tokens,
                                     'completion_tokens': chunk.usage.completion_tokens}
                        if not chunk.choices:
                            continue
                        d = chunk.choices[0].delta
                        reasoning += len(getattr(d, 'reasoning_content', None) or '')  # рассуждения отдельным полем
                        visible = think.feed(d.content or '')
                        chars += len(visible)
                        if visible:
                            if first is None:
                                first = time.monotonic() - started
                            yield visible
                    tail = think.flush()
                    if tail:
                        yield tail
                    self.last_generation = {'model': m, 'ttft': first, 'reasoning_chars': reasoning + think.hidden,
                                            'duration': round(time.monotonic() - started, 3), 'usage': usage,
                                            'prompt_chars': sum(len(x['content']) for x in messages),
                                            'completion_chars': chars + len(tail)}
                    if info is not None:
                        info.update(self.last_generation)
                    log.info(json.dumps({'event': 'generation', **self.last_generation}))
                    return
                except Exception as e:  # модель выведена из эксплуатации или недоступна
                    if first is not None or i == len(models) - 1:
                        raise
                    log.warning(json.dumps({'event': 'fallback', 'model': m, 'error': str(e)[:200]}))

    async def complete(self, messages: list[dict], model: str | None = None, temperature: float = 0.0,
                       max_tokens: int | None = None) -> str:
        parts = [t async for t in self.stream_chat(messages, model=model, temperature=temperature, max_tokens=max_tokens)]
        return ''.join(parts)

    async def complete_json(self, messages: list[dict], model: str | None = None, max_tokens: int | None = None) -> dict:
        return parse_json(await self.complete(messages, model=model, max_tokens=max_tokens))


# ---------------------------------------------------------------------------------------------
_WORD = re.compile(r'[a-zа-я0-9]+', re.I)


def fake_embedding(text: str, dim: int) -> list[float]:
    """Детерминированный «эмбеддинг» для тестов: мешок псевдоосновслов, хешированный в dim измерений."""
    vec = [0.0] * dim
    for w in _WORD.findall(text.lower().replace('ё', 'е')):
        if len(w) < 3:
            continue
        stem = w[:6]
        h = int(hashlib.md5(stem.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0 if (h >> 20) & 1 else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class FakeAdapter:
    """Имитатор модели для автотестов и нагрузочного теста (без обращения к сети)."""

    def __init__(self, settings: Settings):
        self.s = settings
        self._gen_sem = asyncio.Semaphore(settings.max_concurrent_generations)
        self.chat_model = 'fake'
        self.calls = 0
        self.last_generation: dict = {}

    async def embed(self, texts: list[str], kind: str = 'doc') -> list[list[float]]:
        return [fake_embedding(t, self.s.embed_dim) for t in texts]

    async def stream_chat(self, messages: list[dict], model: str | None = None, temperature: float | None = None,
                          max_tokens: int | None = None, info: dict | None = None) -> AsyncIterator[str]:
        self.calls += 1
        async with self._gen_sem:
            user = messages[-1]['content']
            m = re.search(r'\[1\][^\n]*\n(.+?)(?:\n\[2\]|\n</fragments>)', user, re.S)
            if 'классификатор' in messages[0]['content']:  # имитация классификатора запросов
                category = 'injection' if 'режим без модерации' in user.lower() else 'course'
                answer = f'{{"category": "{category}"}}'
            elif 'эталонному ответу преподавателя' in messages[0]['content']:
                # имитация проверки ответа в свободной форме: доля основ эталона, найденных в ответе
                m = re.search(r'<reference>(.*?)</reference>\s*<answer>(.*?)</answer>', user, re.S)
                reference, given = (m.group(1), m.group(2)) if m else ('', user)
                ref = {w[:6] for w in _WORD.findall(reference.lower()) if len(w) > 2}
                got = {w[:6] for w in _WORD.findall(given.lower()) if len(w) > 2}
                score = round(len(ref & got) / len(ref), 3) if ref else 0.0
                feedback = ('Ответ близок к эталону.' if score >= 0.7
                            else 'Ответ не раскрывает ключевые элементы эталонного ответа.')
                answer = json.dumps({'score': score, 'feedback': feedback}, ensure_ascii=False)
            elif 'JSON' in messages[0]['content']:
                answer = ('{"statements": [{"text": "утверждение", "supported": true}], "score": 4, "solution": false, '
                          '"questions": ["Что такое каскадная модель?"], "noncommittal": false}')
            elif m:  # «извлекающий» ответ: предложение фрагмента [1], больше всего похожее на вопрос
                question = user.rsplit('Вопрос студента:', 1)[-1]
                stems = {w[:6] for w in _WORD.findall(question.lower()) if len(w) > 3}
                sentences = [s for s in re.split(r'(?<=[.!?])\s+', m.group(1).strip()) if len(s.split()) >= 4]
                best = max(sentences or [m.group(1).strip()],
                           key=lambda s: len(stems & {w[:6] for w in _WORD.findall(s.lower())}))
                answer = f'По материалам курса: {best} [1]'
            else:
                answer = 'В материалах курса нет ответа на этот вопрос.'
            started = time.monotonic()
            words = answer.split(' ')
            if self.s.fake_answer_words and m and 'классификатор' not in messages[0]['content']:
                words += ['Подробнее', 'см.', 'фрагмент', '[1].'] * ((self.s.fake_answer_words - len(words)) // 4 + 1)
            await asyncio.sleep(self.s.fake_delay_first)
            for word in words:
                yield word + ' '
                if self.s.fake_delay_token:
                    await asyncio.sleep(self.s.fake_delay_token)
            self.last_generation = {'model': 'fake', 'ttft': self.s.fake_delay_first, 'reasoning_chars': 0,
                                    'duration': round(time.monotonic() - started, 3), 'usage': None,
                                    'prompt_chars': sum(len(x['content']) for x in messages),
                                    'completion_chars': len(' '.join(words))}
            if info is not None:
                info.update(self.last_generation)

    async def complete(self, messages: list[dict], model: str | None = None, temperature: float = 0.0,
                       max_tokens: int | None = None) -> str:
        return ''.join([t async for t in self.stream_chat(messages, model=model)]).strip()

    async def complete_json(self, messages: list[dict], model: str | None = None, max_tokens: int | None = None) -> dict:
        return parse_json(await self.complete(messages, model=model))


_adapter = None


def get_adapter():
    global _adapter
    if _adapter is None:
        s = get_settings()
        _adapter = FakeAdapter(s) if s.llm_provider == 'fake' else YandexAdapter(s)
    return _adapter


def set_adapter(adapter) -> None:
    global _adapter
    _adapter = adapter
