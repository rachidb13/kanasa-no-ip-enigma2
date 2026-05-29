"""T050 — provider registry pluggability test (FR-023)."""
from __future__ import annotations

from providers import registry
from providers.base import Provider, ProviderResult, UpdateOutcome
from providers.registry import register


def test_dummy_provider_appears_in_registry_without_ui_changes() -> None:
    @register
    class DummyProvider(Provider):
        id = "dummy"
        display_name = "Dummy"
        default_user_agent = "Dummy/1.0"

        def build_request(self, username, password, hostnames, user_agent):
            return ("https://example.com/dummy", {
                "User-Agent": user_agent,
                "Authorization": "Basic xxx",
            })

        def parse_response(self, http_status, body_text, targeted_hostnames):
            return ProviderResult(
                per_hostname={h: UpdateOutcome.OK_UPDATED for h in targeted_hostnames},
                raw_truncated=body_text[:512],
            )

    assert "dummy" in registry.all_ids()
    assert ("dummy", "Dummy") in registry.all_display()
    inst = registry.get("dummy")
    assert isinstance(inst, DummyProvider)
    url, headers = inst.build_request("u", "p", ["a.example.com"], "UA")
    assert url.startswith("https://")
    result = inst.parse_response(200, "ok", ["a.example.com"])
    assert result.per_hostname["a.example.com"] == UpdateOutcome.OK_UPDATED


def test_noip_provider_is_registered_at_import() -> None:
    assert "noip" in registry.all_ids()
    assert ("noip", "No-IP") in registry.all_display()

