import json
import os

import pytest

from pi2x.provider import ProviderError
from pi2x.providers.openai_compatible import OpenAICompatibleProvider
from pi2x.providers.settings import (
    load_saved_provider,
    save_openai_compatible,
    save_vscode_selection,
    saved_provider_summary,
)


def test_openai_compatible_profile_is_saved_and_loaded(monkeypatch, tmp_path):
    profile_path = tmp_path / "provider.json"
    monkeypatch.setenv("PI2X_PROVIDER_SETTINGS", str(profile_path))

    saved = save_openai_compatible(
        "https://provider.example/v1", "tool-model", "test-secret", 75
    )
    raw_profile = profile_path.read_text(encoding="utf-8")
    provider = load_saved_provider()

    assert saved == {"provider": "OpenAI-compatible", "model": "tool-model"}
    assert "test-secret" not in raw_profile
    assert isinstance(provider, OpenAICompatibleProvider)
    assert provider.model == "tool-model"
    assert provider.api_key == "test-secret"
    if os.name != "nt":
        credential_path = profile_path.with_name(f"{profile_path.name}.credentials")
        assert json.loads(credential_path.read_text(encoding="utf-8")) == {
            "openai_compatible": "test-secret"
        }
        assert credential_path.stat().st_mode & 0o777 == 0o600
    assert saved_provider_summary() == {
        "provider": "OpenAI-compatible",
        "model": "tool-model",
        "base_url": "https://provider.example/v1",
    }


def test_blank_key_preserves_existing_key_for_same_endpoint_when_model_changes(monkeypatch, tmp_path):
    profile_path = tmp_path / "provider.json"
    monkeypatch.setenv("PI2X_PROVIDER_SETTINGS", str(profile_path))
    save_openai_compatible("https://provider.example/v1", "tool-model", "test-secret")

    save_openai_compatible("https://provider.example/v1", "another-model", "")

    provider = load_saved_provider()
    assert provider.api_key == "test-secret"
    assert provider.model == "another-model"


def test_invalid_endpoint_is_not_saved(monkeypatch, tmp_path):
    profile_path = tmp_path / "provider.json"
    monkeypatch.setenv("PI2X_PROVIDER_SETTINGS", str(profile_path))

    with pytest.raises(ProviderError, match="HTTPS"):
        save_openai_compatible("http://provider.example/v1", "tool-model", "secret")

    assert not profile_path.exists()


def test_vscode_selection_profile_contains_no_credentials(monkeypatch, tmp_path):
    profile_path = tmp_path / "provider.json"
    monkeypatch.setenv("PI2X_PROVIDER_SETTINGS", str(profile_path))

    save_vscode_selection("publisher/model")

    assert json.loads(profile_path.read_text(encoding="utf-8")) == {
        "version": 1,
        "provider": "vscode",
        "model": "publisher/model",
    }


def test_windows_refuses_plaintext_saved_api_key(monkeypatch, tmp_path):
    if os.name != "nt":
        pytest.skip("Windows DPAPI policy")
    profile_path = tmp_path / "provider.json"
    monkeypatch.setenv("PI2X_PROVIDER_SETTINGS", str(profile_path))
    profile_path.write_text(json.dumps({
        "version": 1,
        "provider": "openai_compatible",
        "base_url": "https://provider.example/v1",
        "model": "tool-model",
        "api_key": "plaintext-secret",
    }), encoding="utf-8")

    with pytest.raises(ProviderError, match="plaintext API key"):
        load_saved_provider()