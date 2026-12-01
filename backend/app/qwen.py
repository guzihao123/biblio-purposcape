"""OpenAI-compatible Qwen chat client for structured JSON responses."""

import json
import os
import re

from app.config import get_settings
from app.model_profiles import get_model_profile
from app.recovery import retry_call

try:
    from openai import OpenAI
except ImportError:  # Keep fake/offline analysis usable before production deps install.
    OpenAI = None

try:
    import httpx
except ImportError:  # openai normally installs httpx; keep fakes usable without it.
    httpx = None


def _request_timeout(seconds):
    """Bound connection setup separately from the long generation read budget."""
    if httpx is None:
        return seconds
    return httpx.Timeout(float(seconds), connect=min(10.0, float(seconds)))


class ChatModel:
    """Small synchronous Qwen adapter; credentials come only from the environment."""

    def __init__(self, client=None, model=None, thinking=False, request_timeout=None):
        settings = get_settings()
        self.model = (
            model
            or os.environ.get('QWEN_MODEL')
            or settings.qwen_model
            or 'qwen-plus'
        )
        self.thinking = thinking
        self.profile = get_model_profile(self.model, thinking)
        self.request_timeout = request_timeout if request_timeout is not None else (600 if thinking else 90)
        self.attempts = 2 if (self.thinking or self.request_timeout >= 300) else 4
        if client is not None:
            self._client = client
            return

        api_key = os.environ.get('QWEN_API_KEY') or settings.qwen_api_key
        base_url = os.environ.get('QWEN_BASE_URL') or settings.qwen_base_url
        if not api_key:
            raise RuntimeError('QWEN_API_KEY is required for Qwen analysis')
        if not base_url:
            raise RuntimeError('QWEN_BASE_URL is required for Qwen analysis')
        if OpenAI is None:
            raise RuntimeError('The openai package is required for live Qwen analysis')
        timeout = 600 if self.thinking else 90
        self._client = OpenAI(api_key=api_key, base_url=base_url, timeout=timeout, max_retries=0)

    def _system_prompt(self, system_prompt):
        if self.profile.prompt_style != 'deepseek_thinking':
            return system_prompt
        return (
            system_prompt
            + '\n\n输出契约：只输出一个 JSON 对象，不要 Markdown 代码块、不要解释、不要前后缀。'
              '必须使用 payload schema 中的同名键；示例：{"key": "value"}。'
        )

    def _parse_json(self, response):
        try:
            choice = response.choices[0]
            message = choice.message
        except (AttributeError, IndexError, TypeError) as error:
            raise ValueError('Qwen response did not contain valid JSON') from error
        if getattr(choice, 'finish_reason', None) == 'length':
            raise ValueError('Qwen response was truncated by max_tokens')
        text = str(getattr(message, 'content', '') or '').strip()
        if not text:
            text = str(getattr(message, 'reasoning_content', '') or '').strip()
        if not text:
            raise ValueError('Qwen response did not contain JSON content')
        fenced = re.sub(r'^```(?:json)?\s*', '', text, flags=re.I)
        fenced = re.sub(r'\s*```$', '', fenced).strip()
        try:
            parsed = json.loads(fenced)
        except json.JSONDecodeError:
            starts = [index for index in (fenced.find('{'), fenced.find('[')) if index >= 0]
            if not starts:
                raise ValueError('Qwen response did not contain valid JSON') from None
            try:
                parsed, _ = json.JSONDecoder().raw_decode(fenced[min(starts):])
            except json.JSONDecodeError as error:
                raise ValueError('Qwen response did not contain valid JSON') from error
        if not isinstance(parsed, (dict, list)):
            raise ValueError('Qwen response must be a valid JSON object or array')
        return parsed

    def complete_json(self, system_prompt, payload):
        """Request one JSON object/array and decode it without accepting prose."""

        kwargs = {
            'model': self.model,
            'messages': [
                {'role': 'system', 'content': self._system_prompt(system_prompt)},
                {
                    'role': 'user',
                    'content': json.dumps(payload, ensure_ascii=False),
                },
            ],
            'timeout': _request_timeout(self.request_timeout),
        }
        if self.profile.supports_json_mode:
            kwargs['response_format'] = {'type': 'json_object'}
        extra_body = {}
        if self.profile.supports_thinking:
            extra_body[self.profile.thinking_parameter] = self.thinking
            if self.thinking and self.profile.reasoning_effort:
                extra_body['reasoning_effort'] = self.profile.reasoning_effort
        if extra_body:
            kwargs['extra_body'] = extra_body
        if self.profile.max_output_tokens:
            kwargs['max_tokens'] = self.profile.max_output_tokens

        response = retry_call(
            lambda: self._client.chat.completions.create(**kwargs),
            attempts=self.attempts,
            base_delay=3.0 if self.thinking else 1.0,
            max_delay=15.0 if self.thinking else 8.0,
        )
        return self._parse_json(response)
