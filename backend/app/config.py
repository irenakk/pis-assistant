"""Настройки приложения. Все параметры задаются переменными окружения (файл .env)."""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8', extra='ignore')

    # --- база данных и файлы
    database_url: str = 'postgresql+asyncpg://pis:pis@db:5432/pis'
    files_dir: str = '/data/files'

    # --- безопасность
    jwt_secret: str = 'change-me'
    jwt_ttl_hours: int = 24 * 7
    teacher_login: str = ''
    teacher_password: str = ''

    # --- платформа языковых моделей (OpenAI-совместимый API Yandex AI Studio)
    llm_provider: str = 'yandex'            # yandex | fake (имитатор для тестов)
    llm_base_url: str = 'https://ai.api.cloud.yandex.net/v1'
    yandex_api_key: str = ''
    yandex_folder_id: str = ''
    chat_model: str = 'gpt://{folder}/qwen3.6-35b-a3b/latest'
    fallback_model: str = 'gpt://{folder}/aliceai-llm/latest'
    judge_model: str = 'gpt://{folder}/aliceai-llm/latest'
    embed_doc_model: str = 'emb://{folder}/text-embeddings-v2-doc/latest'
    embed_query_model: str = 'emb://{folder}/text-embeddings-v2-query/latest'
    embed_dim: int = 256
    max_concurrent_generations: int = 2     # квота платформы без подписки
    embed_rps: float = 8.0                  # квота: 10 запросов эмбеддингов в секунду
    temperature: float = 0.2
    max_answer_tokens: int = 900
    # управление режимом рассуждений основной модели (подбирается командой python -m app.cli check-llm)
    chat_reasoning_effort: str = 'none'     # none отключает рассуждения Qwen, иначе ответ не помещается в лимит токенов
    chat_extra_body: str = ''               # JSON с дополнительными полями запроса, например отключение рассуждений
    llm_stream_usage: bool = False          # запрашивать число токенов в потоковом ответе (stream_options)
    # порог смысловой близости, при котором ответ в свободной форме считается верным (калибровка: eval.grading_eval)
    answer_threshold: float = 0.7
    # порог резервной лексической оценки: ее шкала ниже, чем у оценки модели
    answer_lexical_threshold: float = 0.22
    grading_model: str = ''                 # пусто – основная модель; иначе URI модели-проверяющего

    # --- второй уровень фильтра запросов: классификация запроса языковой моделью
    guard_llm: bool = True
    guard_model: str = ''                   # пусто – основная модель

    # --- параметры конвейера RAG
    top_k: int = 5
    candidates: int = 20
    rrf_k: int = 60
    min_similarity: float = 0.50            # калибровка на эталонном наборе: python -m eval.run
    chunk_size: int = 1200                   # символов (несколько сотен токенов)
    chunk_overlap: int = 200
    history_messages: int = 6
    max_question_chars: int = 1000
    topic_threshold: float = 0.30

    # --- наблюдаемость (необязательно)
    langfuse_public_key: str = ''
    langfuse_secret_key: str = ''
    langfuse_host: str = ''

    # --- имитатор модели (только для тестов и нагрузочного теста)
    fake_delay_first: float = Field(0.0, description='задержка до первого токена, с')
    fake_delay_token: float = Field(0.0, description='задержка между словами ответа, с')
    fake_answer_words: int = Field(0, description='минимальная длина ответа в словах (0 – без дополнения)')

    def model_uri(self, template: str) -> str:
        return template.replace('{folder}', self.yandex_folder_id)


@lru_cache
def get_settings() -> Settings:
    return Settings()
