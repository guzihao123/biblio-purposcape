from app.config import Settings


def test_qwen_values_load_from_dotenv(tmp_path):
    env_file = tmp_path / '.env'
    env_file.write_text(
        'QWEN_API_KEY=dummy-key\n'
        'QWEN_BASE_URL=https://example.invalid/v1\n'
        'QWEN_MODEL=dummy-model\n',
        encoding='utf-8',
    )

    settings = Settings(_env_file=env_file)

    assert settings.qwen_api_key == 'dummy-key'
    assert settings.qwen_base_url == 'https://example.invalid/v1'
    assert settings.qwen_model == 'dummy-model'