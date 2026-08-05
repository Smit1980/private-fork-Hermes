from __future__ import annotations

import importlib.util
from pathlib import Path


PLUGIN_PATH = Path(__file__).parents[1] / "hermes-plugin" / "__init__.py"


def load_plugin():
    spec = importlib.util.spec_from_file_location("telegram_stories_test_plugin", PLUGIN_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_status_reports_only_capabilities(monkeypatch):
    plugin = load_plugin()
    monkeypatch.setattr(plugin, "_settings", lambda: ("secret-token", "connection-id"))
    monkeypatch.setattr(
        plugin,
        "_connection_status",
        lambda *_args: {"enabled": True, "can_manage_stories": True},
    )

    result = plugin.handle_telegram_story({"action": "status"})

    assert '"success": true' in result
    assert "secret-token" not in result
    assert "connection-id" not in result


def test_publish_requires_explicit_confirmation(monkeypatch):
    plugin = load_plugin()
    monkeypatch.setattr(plugin, "_settings", lambda: ("secret-token", "connection-id"))
    monkeypatch.setattr(
        plugin,
        "_connection_status",
        lambda *_args: {"enabled": True, "can_manage_stories": True},
    )

    result = plugin.handle_telegram_story(
        {"action": "publish_photo", "path": "C:/not-used.jpg"}
    )

    assert '"success": false' in result
    assert "confirm=true" in result
    assert "secret-token" not in result


def test_missing_connection_does_not_call_telegram(monkeypatch):
    plugin = load_plugin()
    monkeypatch.setattr(plugin, "_settings", lambda: ("secret-token", None))

    result = plugin.handle_telegram_story({"action": "status"})

    assert '"configured": false' in result
    assert "business_connection_id" in result
