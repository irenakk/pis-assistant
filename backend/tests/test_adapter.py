"""Модульные тесты адаптера платформы Yandex AI Studio с подменой клиента OpenAI (без обращения к сети)."""
from types import SimpleNamespace

import pytest

from app.config import Settings
from app.llm.adapter import YandexAdapter


def chunk(content=None, reasoning=None, usage=None):
    delta = SimpleNamespace(content=content, reasoning_content=reasoning)
    return SimpleNamespace(choices=[SimpleNamespace(delta=delta)] if usage is None else [], usage=usage)


class StubCompletions:
    def __init__(self, scripts):
        self.scripts, self.calls = scripts, []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        script = self.scripts[kwargs['model']]
        if isinstance(script, Exception):
            raise script

        async def gen():
            for c in script:
                yield c
        return gen()


def make_adapter(scripts, **overrides) -> tuple[YandexAdapter, StubCompletions]:
    s = Settings(llm_provider='yandex', yandex_api_key='test-key', yandex_folder_id='b1gtest', embed_rps=1000,
                 **overrides)
    a = YandexAdapter(s)
    stub = StubCompletions({a.chat_model: scripts[0], a.fallback_model: scripts[1]})
    a.client = SimpleNamespace(chat=SimpleNamespace(completions=stub))
    return a, stub


async def test_stream_hides_reasoning_and_collects_usage():
    usage = SimpleNamespace(prompt_tokens=1200, completion_tokens=40)
    a, stub = make_adapter([[chunk(reasoning='думаю…'), chunk('<think>план</think>'), chunk('Каскадная '),
                             chunk('модель [1]'), chunk(usage=usage)], []],
                           chat_extra_body='{"chat_template_kwargs": {"enable_thinking": false}}',
                           chat_reasoning_effort='low', llm_stream_usage=True)
    info = {}
    text = ''.join([t async for t in a.stream_chat([{'role': 'user', 'content': 'вопрос'}], info=info)])
    assert text == 'Каскадная модель [1]'
    assert info['reasoning_chars'] == len('думаю…') + len('план')
    assert info['usage'] == {'prompt_tokens': 1200, 'completion_tokens': 40} and info['model'] == a.chat_model
    call = stub.calls[0]
    assert call['model'] == 'gpt://b1gtest/qwen3.6-35b-a3b/latest' and call['stream'] is True
    assert call['extra_body'] == {'chat_template_kwargs': {'enable_thinking': False}}
    assert call['reasoning_effort'] == 'low' and call['stream_options'] == {'include_usage': True}


async def test_fallback_model_when_main_model_fails():
    a, stub = make_adapter([RuntimeError('model is deprecated'), [chunk('Ответ резервной модели')]],
                           chat_extra_body='{"x": 1}')
    info = {}
    text = ''.join([t async for t in a.stream_chat([{'role': 'user', 'content': 'вопрос'}], info=info)])
    assert text == 'Ответ резервной модели' and info['model'] == a.fallback_model
    assert 'extra_body' not in stub.calls[1]  # параметры основной модели резервной не передаются


async def test_no_fallback_after_first_token():
    async def broken():
        yield chunk('Начало ')
        raise RuntimeError('обрыв соединения')

    a, stub = make_adapter([[], [chunk('не должно использоваться')]])
    stub.scripts[a.chat_model] = None

    async def create(**kwargs):
        stub.calls.append(kwargs)
        return broken()
    a.client.chat.completions.create = create
    with pytest.raises(RuntimeError):
        _ = [t async for t in a.stream_chat([{'role': 'user', 'content': 'вопрос'}])]
    assert len(stub.calls) == 1  # студент уже видел часть ответа – повтор другой моделью недопустим


def test_requests_disable_data_logging_on_platform():
    s = Settings(llm_provider='yandex', yandex_api_key='test-key', yandex_folder_id='b1gtest')
    assert YandexAdapter(s).client.default_headers['x-data-logging-enabled'] == 'false'


async def test_embeddings_one_string_per_request_and_dimension_check():
    a, _ = make_adapter([[], []], embed_dim=3)
    sent = []

    async def create(**kwargs):
        sent.append(kwargs['input'])
        return SimpleNamespace(data=[SimpleNamespace(embedding=[0.1, 0.2, 0.3])])
    a.client.embeddings = SimpleNamespace(create=create)
    vecs = await a.embed(['первый', 'второй'], kind='query')
    assert sent == ['первый', 'второй'] and len(vecs) == 2
    a.s = a.s.model_copy(update={'embed_dim': 4})
    with pytest.raises(RuntimeError):
        await a.embed(['третий'])
