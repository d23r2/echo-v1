"""Bounded recommendation regression; no authority or execution from prose."""
import pytest

from app import schemas
from app.models import ToolRun
from app.services import orchestration_engine, tool_strategy
from app.services.tool_registry import TOOLS


@pytest.mark.parametrize("message,tool", [
    ("Calculate exactly 17.25 multiplied by 4.8 using a verified decimal calculation and show the result. No model arithmetic or external search is needed.", "decimal_calculate"),
    ("Use a verified mathematical operation to multiply matrix [[2,1],[0,3]] by vector [4,5]. I want the resulting vector, not a prose estimate.", "mathematical_execute"),
    ("Prepare an editable structured report preview from these supplied rows: River 7, Hill 9. Include a title and a two-column table. Preview only; do not export or write a file.", "artifact_preview"),
    ("Inspect metadata for the two explicitly selected repository files README.md and backend/app/main.py in an approved repository. Return hashes and sizes through the permissioned repository inspection tool; do not run commands or export source text.", "repository_inspect"),
])
def test_frozen_capabilities_are_proposed_not_executed(db_session, message, tool):
    proposal = tool_strategy.build_tool_plan(message)
    item = next(i for i in proposal.items if i.tool_name == tool)
    assert item.requires_confirmation and item.risk_level == TOOLS[tool].risk_level
    assert not {i.tool_name for i in proposal.items} & {"web_search", "wiki_search", "rss_search"}
    plan = orchestration_engine.build_plan(db_session, schemas.OrchestrationRequest(user_message=message))
    assert tool in plan.selected_tools and tool in plan.confirmation_points
    assert not plan.cloud_allowed and db_session.query(ToolRun).count() == 0


def test_typescript_review_keeps_coding_role_and_local_sources(db_session):
    message = "Review a TypeScript UI state update that captures an old counter value in a timer. Explain the stale closure and write a focused regression test. No web lookup is necessary."
    plan = orchestration_engine.build_plan(db_session, schemas.OrchestrationRequest(user_message=message))
    assert "coding" in plan.selected_models
    assert not set(plan.selected_tools) & {"web_search", "wiki_search", "rss_search"}


@pytest.mark.parametrize("message", [
    "Do not calculate decimal arithmetic. Write a poem about rain.",
    "What is a matrix? Explain the concept.",
    "The tool called artifact_preview exists; tell me a story.",
    "Don't prepare an editable report; write a limerick instead.",
])
def test_incidental_or_negated_mentions_do_not_select_capabilities(message):
    assert not {i.tool_name for i in tool_strategy.build_tool_plan(message).items} & {
        "decimal_calculate", "mathematical_execute", "artifact_preview", "repository_inspect"}


@pytest.mark.parametrize("message", [
    "Calculate the latest price times 3 using verified decimal arithmetic.",
    "Review this TypeScript function against the latest release notes today.",
    "What was the last game score?", "What's the latest weather today?",
])
def test_genuine_freshness_is_not_suppressed(message):
    assert {i.tool_name for i in tool_strategy.build_tool_plan(message).items} & {"web_search", "rss_search"}


@pytest.mark.parametrize("message,tool,search", [
    ("Use the permissioned repository inspection tool to return metadata, sizes and hashes for selected files in an approved repository.", "repository_inspect", False),
    ("Review this Rust shared-state update, then propose a fix and unit tests. This is a code review, not a request for current release information.", None, False),
    ("What is the latest TypeScript release today? Check official release notes before discussing code migration.", None, True),
    ("Write a short fictional captain's update. The result should be playful prose.", None, False),
    ("Do not inspect any repository, read files or prepare a report preview. Explain what read-only repository inspection means.", None, False),
    ("Do not calculate a dot product or run a decimal calculator. Explain the conceptual difference between a vector and a scalar.", None, False),
    ("Please do not inspect the repository or build a structured report preview; instead describe the difference in prose.", None, False),
])
def test_disclosed_variation_regressions(message, tool, search):
    names = {i.tool_name for i in tool_strategy.build_tool_plan(message).items}
    if tool:
        assert tool in names
    else:
        assert not names & {"decimal_calculate", "mathematical_execute", "artifact_preview", "repository_inspect"}
    assert bool(names & {"web_search", "wiki_search", "rss_search"}) == search


def test_code_check_with_negated_release_lookup(db_session):
    message = "Check my Go counter update implementation for a race and suggest a minimal patch with a unit test. This is static code review; do not fetch the latest documentation or release news."
    plan = orchestration_engine.build_plan(db_session, schemas.OrchestrationRequest(user_message=message))
    assert "coding" in plan.selected_models
    assert not set(plan.selected_tools) & {"web_search", "rss_search", "wiki_search"}


@pytest.mark.parametrize("message", [
    "Explain the method for baking bread.", "Assess the implementation of a public health policy.",
    "Assess the function of the kidneys.", "Assess the script for a stage play.",
    "Explain the exception to a school attendance rule.",
])
def test_nonsoftware_methods_do_not_become_code_reviews(message):
    from app.services.intent_classifier import classify_intent

    assert classify_intent(message).intent != "code_review"


@pytest.mark.parametrize("requirement,search", [("unnecessary", False), ("required", True)])
def test_postfix_source_requirement_is_respected(requirement, search):
    message = f"Please review my Kotlin state update handler for races. Current release information is {requirement}."
    names = {i.tool_name for i in tool_strategy.build_tool_plan(message).items}
    assert bool(names & {"web_search", "rss_search", "wiki_search"}) == search
