from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelProfile:
    model: str
    family: str
    supports_json_mode: bool
    supports_thinking: bool
    thinking_parameter: str
    reasoning_effort: str | None
    max_output_tokens: int | None
    prompt_style: str
    deterministic_c_body: bool


def get_model_profile(model, thinking=False):
    name = str(model or '').strip()
    lowered = name.lower()
    if lowered.startswith('deepseek'):
        return ModelProfile(
            model=name,
            family='deepseek',
            # DeepSeek does not recommend thinking + response_format=json_object together.
            supports_json_mode=not thinking,
            supports_thinking=True,
            thinking_parameter='enable_thinking',
            reasoning_effort='high' if thinking else None,
            max_output_tokens=32768 if thinking else 8192,
            prompt_style='deepseek_thinking' if thinking else 'default',
            # DeepSeek drifts on the long C1/C2 prose contract even without thinking;
            # deterministic bodies keep the structure and word range stable.
            deterministic_c_body=True,
        )
    return ModelProfile(
        model=name,
        family='qwen',
        supports_json_mode=True,
        supports_thinking=True,
        thinking_parameter='enable_thinking',
        reasoning_effort=None,
        max_output_tokens=None,
        prompt_style='default',
        deterministic_c_body=False,
    )