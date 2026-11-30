from types import SimpleNamespace

import pytest

from app.model_profiles import get_model_profile
from app.qwen import ChatModel


class FakeCompletions:
    def __init__(self, content='{"ok": true}', reasoning='', finish_reason='stop'):
        self.kwargs = None
        self.content = content
        self.reasoning = reasoning
        self.finish_reason = finish_reason

    def create(self, **kwargs):
        self.kwargs = kwargs
        message = SimpleNamespace(content=self.content, reasoning_content=self.reasoning)
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason=self.finish_reason)])


def fake_model(model, thinking, **response):
    completions = FakeCompletions(**response)
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return ChatModel(client=client, model=model, thinking=thinking), completions


def test_deepseek_thinking_profile_disables_json_mode():
    profile = get_model_profile('deepseek-v4.1-flash-1017', thinking=True)
    assert profile.family == 'deepseek'
    assert profile.supports_json_mode is False
    assert profile.deterministic_c_body is True
    assert profile.max_output_tokens == 32768


def test_deepseek_non_thinking_profile_still_uses_deterministic_c_body():
    profile = get_model_profile('deepseek-v4.1-flash-1017', thinking=False)
    assert profile.family == 'deepseek'
    assert profile.supports_json_mode is True
    assert profile.deterministic_c_body is True
    assert profile.max_output_tokens == 8192


def test_deepseek_thinking_request_uses_thinking_without_json_object():
    model, completions = fake_model('deepseek-v4.1-flash-1017', True)

    assert model.complete_json('系统提示', {'schema': 'x'}) == {'ok': True}

    kwargs = completions.kwargs
    assert 'response_format' not in kwargs
    assert kwargs['max_tokens'] == 32768
    assert kwargs['extra_body']['enable_thinking'] is True
    assert kwargs['extra_body']['reasoning_effort'] == 'high'
    assert '只输出一个 JSON 对象' in kwargs['messages'][0]['content']


def test_qwen_thinking_request_keeps_json_object():
    model, completions = fake_model('qwen3.7-plus', True)

    assert model.complete_json('系统提示', {'schema': 'x'}) == {'ok': True}

    kwargs = completions.kwargs
    assert kwargs['response_format'] == {'type': 'json_object'}
    assert kwargs['extra_body']['enable_thinking'] is True
    assert 'max_tokens' not in kwargs
    assert '只输出一个 JSON 对象' not in kwargs['messages'][0]['content']


def test_json_parser_accepts_fenced_and_surrounded_objects():
    model, _ = fake_model('deepseek-v4.1-flash-1017', True, content='前缀\n```json\n{"ok": true}\n```\n后缀')
    assert model.complete_json('系统提示', {}) == {'ok': True}


def test_json_parser_uses_reasoning_content_when_content_is_blank():
    model, _ = fake_model('deepseek-v4.1-flash-1017', True, content='   ', reasoning='{"components": {}}')
    assert model.complete_json('系统提示', {}) == {'components': {}}


def test_blank_json_content_is_rejected():
    model, _ = fake_model('deepseek-v4.1-flash-1017', True, content='   ', reasoning='思考过程没有 JSON')
    with pytest.raises(ValueError, match='JSON'):
        model.complete_json('系统提示', {})


def test_truncated_json_is_rejected():
    model, _ = fake_model('deepseek-v4.1-flash-1017', True, content='{"ok": tru', finish_reason='length')
    with pytest.raises(ValueError, match='truncated'):
        model.complete_json('系统提示', {})