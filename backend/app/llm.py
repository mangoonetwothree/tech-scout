import json
from typing import TypeVar

from openai import AsyncOpenAI
from pydantic import BaseModel

from .config import get_settings

T = TypeVar("T", bound=BaseModel)


async def structured(prompt: str, schema: type[T]) -> T:
    settings = get_settings()
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY 未配置，无法执行真实调研")
    client = AsyncOpenAI(api_key=settings.openai_api_key, base_url=settings.openai_base_url)
    response = await client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": "你是严谨的技术调研助手。只输出符合给定 JSON Schema 的 JSON，不输出 Markdown。"},
            {"role": "user", "content": f"JSON Schema:\n{json.dumps(schema.model_json_schema(), ensure_ascii=False)}\n\n任务：\n{prompt}"},
        ],
        response_format={"type": "json_object"},
    )
    return schema.model_validate_json(response.choices[0].message.content or "{}")


async def markdown(prompt: str) -> str:
    settings = get_settings()
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY 未配置，无法生成报告")
    client = AsyncOpenAI(api_key=settings.openai_api_key, base_url=settings.openai_base_url)
    response = await client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": "你是严谨的技术调研报告作者。只依据给定证据写中文 Markdown；事实、推断和建议必须明确区分。"},
            {"role": "user", "content": prompt},
        ],
    )
    return response.choices[0].message.content or ""

