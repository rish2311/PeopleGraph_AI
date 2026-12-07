"""Unit tests for campaign snapshot → n8n payload mapping."""

from app.core.config import settings
from app.modules.campaigns.snapshot import (
    campaign_config_for_n8n,
    campaign_config_snapshot,
    effective_system_prompt,
)


class _FakeCampaign:
    config_version = 4
    name = "SaaS Ops"
    description = "Warm intros"
    objective = "book_demo"
    target_audience = "Ops managers"
    product_service_context = "Workflow automation"
    value_proposition = "Save time"
    system_prompt = "Use a crisp tone."
    tone_style = "professional"
    personalization_instructions = "Reference company"
    research_instructions = "Check website"
    restrictions = "No pricing claims"
    research_config = {"depth": "light"}
    email_length = "medium"
    call_to_action = "Book a demo"
    email_sending_mode = "require_approval"
    status = "draft"


def test_snapshot_includes_all_generation_fields():
    snap = campaign_config_snapshot(_FakeCampaign())  # type: ignore[arg-type]
    assert snap["system_prompt"] == "Use a crisp tone."
    assert snap["objective"] == "book_demo"
    assert snap["tone_style"] == "professional"
    assert snap["research_config"] == {"depth": "light"}
    assert snap["config_version"] == 4


def test_effective_system_prompt_prefers_snapshot_then_default():
    assert effective_system_prompt({"system_prompt": "Custom"}) == "Custom"
    assert effective_system_prompt({"system_prompt": "  "}) == settings.n8n_default_system_prompt
    assert effective_system_prompt({}) == settings.n8n_default_system_prompt


def test_campaign_config_for_n8n_is_structured():
    snap = campaign_config_snapshot(_FakeCampaign())  # type: ignore[arg-type]
    cfg = campaign_config_for_n8n(snap)
    assert cfg["system_prompt"] == "Use a crisp tone."
    assert cfg["tone"] == "professional"
    assert cfg["tone_style"] == "professional"
    assert cfg["call_to_action"] == "Book a demo"
    assert "lead" not in cfg
