"""Deterministic ledger tests; genuine semantic retrieval is benchmarked separately."""

import json

import pytest
from fastapi.testclient import TestClient

from app import schemas
from app.config import get_settings
from app.models import AtlasEntry
from app.services import permission_center
from app.services import scientific_research as research
from app.services import scientific_sources as sources
from tests.test_scientific_sources import IDENT, QUOTE

pytest_plugins = ["tests.test_scientific_sources"]


@pytest.fixture(autouse=True)
def enabled(monkeypatch):
    monkeypatch.setattr(get_settings(), "scientific_research_enabled", True)


def new_case(db, key="case1"):
    return research.create_case(db, schemas.ResearchCaseCreate(
        operation_key=key, confirmed=True, claim="Reasoning always improves performance",
        author="implementer", scope="A synthetic test, not scientific evidence"))


def evidence(db, root, relation, key):
    source = research.add_source(db, root["id"], schemas.ResearchSourceCreate(
        operation_key="paper", confirmed=True, identifier=IDENT))
    return research.add_evidence(db, root["id"], schemas.ResearchEvidenceCreate(
        operation_key=key, confirmed=True, source_id=source["id"], page=1, quote=QUOTE,
        observation="The synthetic text states a bounded finding", relation=relation,
        limitations="Synthetic text proves no scientific claim"))


def judgment(db, root):
    supporting = evidence(db, root, "supports", "support")
    contrary = evidence(db, root, "contradicts", "contrary")
    return research.add_judgment(db, root["id"], schemas.ResearchJudgmentCreate(
        operation_key="judgment", confirmed=True, observations=["Synthetic observations"],
        interpretation="Cannot infer a universal scientific conclusion from synthetic fixtures",
        assumptions=["The original text is accurately transcribed"], supporting=[supporting["id"]],
        contradicting=[contrary["id"]], explanations=["Domain-specific effect", "Measurement artefact"],
        change_mind=["Reproducible relevant evidence"], uncertainty=["No real study in this unit test"],
        confidence="low", confidence_reason="Synthetic test, no empirical validity"))


def test_permission_and_default_disabled(db_session, monkeypatch):
    monkeypatch.setattr(get_settings(), "scientific_research_enabled", False)
    with pytest.raises(PermissionError, match="disabled"):
        new_case(db_session)
    monkeypatch.setattr(get_settings(), "scientific_research_enabled", True)
    permission_center.set_permission_level(db_session, "memory_write", "disabled")
    with pytest.raises(PermissionError):
        new_case(db_session)
    assert db_session.query(AtlasEntry).count() == 0


def test_confirmation_and_no_network_when_permission_denied(db_session, artifacts):
    with pytest.raises(PermissionError):
        research.create_case(db_session, schemas.ResearchCaseCreate(
            operation_key="x", claim="A bounded claim", author="author", scope="A bounded scope"))
    root = new_case(db_session)
    permission_center.set_permission_level(db_session, "web_search", "disabled")
    with pytest.raises(PermissionError):
        research.add_source(db_session, root["id"], schemas.ResearchSourceCreate(
            operation_key="paper", confirmed=True, identifier=IDENT))
    assert artifacts == []


def test_resume_and_idempotency_preserve_atlas(db_session, artifacts):
    root = new_case(db_session)
    assert new_case(db_session)["id"] == root["id"]
    first = evidence(db_session, root, "supports", "support")
    assert evidence(db_session, root, "supports", "support")["id"] == first["id"]
    assert len(artifacts) == 2
    assert db_session.query(AtlasEntry).count() == 3
    assert first["data"]["relation"] == "supports"
    entry = db_session.get(AtlasEntry, first["id"])
    assert entry.epistemic_status == "Narrative" and entry.verification_status == "unverified"
    with pytest.raises(ValueError, match="conflicts"):
        evidence(db_session, root, "contradicts", "support")


def test_cross_case_and_wrong_quote_rejected(db_session, artifacts):
    root = new_case(db_session)
    item = evidence(db_session, root, "supports", "support")
    another = new_case(db_session, "another")
    data = {**item["data"], "operation_key": "bad", "confirmed": True}
    with pytest.raises(ValueError, match="belong"):
        research.add_evidence(db_session, another["id"], schemas.ResearchEvidenceCreate(**data))
    data["quote"] = "This quote does not occur in the original paper"
    with pytest.raises(ValueError, match="quote not found"):
        research.add_evidence(db_session, root["id"], schemas.ResearchEvidenceCreate(**data))


def test_judgment_review_content_binding_and_artifact_tampering(db_session, artifacts):
    root = new_case(db_session)
    judgment(db_session, root)
    snapshot = research.dossier(db_session, root["id"])
    assert not snapshot["review_current"]
    payload = dict(operation_key="review", confirmed=True, reviewer="implementer",
                   dossier_sha256=snapshot["sha256"], criticism="Criticism is not independent empirical evidence",
                   result="accepted_with_limitations", execution_reference="Separate reviewer execution test")
    with pytest.raises(ValueError, match="separate reviewer"):
        research.add_review(db_session, root["id"], schemas.ResearchReviewCreate(**payload))
    payload["reviewer"] = "independent reviewer"
    research.add_review(db_session, root["id"], schemas.ResearchReviewCreate(**payload))
    assert research.dossier(db_session, root["id"])["review_current"]
    rejection = {**payload, "operation_key": "rejection", "result": "changes_requested"}
    research.add_review(db_session, root["id"], schemas.ResearchReviewCreate(**rejection))
    assert not research.dossier(db_session, root["id"])["review_current"]
    evidence(db_session, root, "qualifies", "additional")
    assert not research.dossier(db_session, root["id"])["review_current"]
    with pytest.raises(ValueError, match="stale"):
        research.add_review(db_session, root["id"], schemas.ResearchReviewCreate(**payload))
    sources.artifact_path(IDENT, "pdf").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="integrity"):
        research.verify(db_session, root["id"], True)


def test_judgment_rejects_wrong_evidence_and_missing_uncertainty(db_session, artifacts):
    root = new_case(db_session)
    record = judgment(db_session, root)
    data = {k: v for k, v in record["data"].items() if k != "epistemic_note"}
    data.update(operation_key="invalid", confirmed=True)
    data["supporting"] = data["contradicting"]
    with pytest.raises(ValueError, match="incorrectly classified"):
        research.add_judgment(db_session, root["id"], schemas.ResearchJudgmentCreate(**data))
    data["uncertainty"] = []
    with pytest.raises(ValueError):
        schemas.ResearchJudgmentCreate(**data)


def test_existing_atlas_edit_invalidates_review(db_session, artifacts):
    root = new_case(db_session)
    judgment(db_session, root)
    before = research.dossier(db_session, root["id"])["sha256"]
    entry = db_session.get(AtlasEntry, root["id"])
    value = json.loads(entry.content)
    value["data"]["scope"] = "A changed scope requires another review"
    from app import atlas
    atlas.update_entry(db_session, entry, schemas.AtlasEntryUpdate(content=research.canonical(value)))
    assert research.dossier(db_session, root["id"])["sha256"] != before


def test_api_is_authenticated_and_feature_gated(monkeypatch):
    from app.main import app

    client = TestClient(app)
    assert client.get("/api/atlas/research/cases/not-a-case", headers={"Authorization": "Bearer invalid"}).status_code == 401
    monkeypatch.setattr(get_settings(), "scientific_research_enabled", False)
    assert client.get("/api/atlas/research/cases/not-a-case").status_code == 403


def test_judgment_does_not_force_fabricated_contradiction(db_session, artifacts):
    root = new_case(db_session)
    record = judgment(db_session, root)
    data = {k: v for k, v in record["data"].items() if k != "epistemic_note"}
    data.update(operation_key="no-contradiction", confirmed=True, contradicting=[])
    with pytest.raises(ValueError, match="never fabricate"):
        research.add_judgment(db_session, root["id"], schemas.ResearchJudgmentCreate(**data))
    data["missing_contradiction_reason"] = "Synthetic coverage only; no empirical contradiction search claimed"
    research.add_judgment(db_session, root["id"], schemas.ResearchJudgmentCreate(**data))


def test_distinct_explanations_required():
    with pytest.raises(ValueError, match="distinct"):
        schemas.ResearchJudgmentCreate.substantive_distinct_items(["Measurement artefact", "Measurement artefact"])


def test_discovery_reuses_existing_search_and_checkpoint(db_session, monkeypatch):
    from app import web_search

    root = new_case(db_session)
    request = schemas.ResearchDiscoveryRequest(operation_key="search", confirmed=True,
                                               query="Published reasoning evidence")
    with pytest.raises(PermissionError, match="SearXNG"):
        research.discover(db_session, root["id"], request)

    monkeypatch.setattr(get_settings(), "web_search_enabled", True)
    calls = []

    def search(query, max_results):
        calls.append(query)
        assert max_results == 5 and query.endswith("site:arxiv.org")
        return web_search.SearchOutcome(results=[web_search.SourceResult(
            source_type="web_search", provider="searxng", title="Untrusted hint", url="https://arxiv.org/abs/2401.12345")], query=query)

    monkeypatch.setattr(web_search, "searxng_search", search)
    record = research.discover(db_session, root["id"], request)
    assert record["data"]["failure"] is None and len(record["data"]["results"]) == 1
    assert research.discover(db_session, root["id"], request)["id"] == record["id"]
    assert len(calls) == 1
    request.query = "Another bounded research question"
    with pytest.raises(ValueError, match="conflicts"):
        research.discover(db_session, root["id"], request)


def test_conflicting_source_key_rejects_before_retrieval(db_session, artifacts, monkeypatch):
    root = new_case(db_session)
    evidence(db_session, root, "supports", "support")
    def unexpected(*args):
        pytest.fail("Conflicting source retry must not retrieve anything")
    monkeypatch.setattr(sources, "retrieve", unexpected)
    with pytest.raises(ValueError, match="source key conflicts"):
        research.add_source(db_session, root["id"], schemas.ResearchSourceCreate(
            operation_key="paper", confirmed=True, identifier="2401.99999v1"))


def test_blank_quote_cannot_be_certified(db_session, artifacts):
    root = new_case(db_session)
    record = evidence(db_session, root, "supports", "support")
    with pytest.raises(ValueError, match="substantive"):
        schemas.ResearchEvidenceCreate(operation_key="blank", **{**record["data"], "quote": " " * 10})
    with pytest.raises(ValueError, match="quote not found"):
        research._check_quote({"page": 1, "quote": " " * 10}, ["Unrelated original text"])


@pytest.mark.parametrize("changed", [[], {"id": "spoofed"}])
def test_mutable_atlas_envelope_fails_closed(db_session, changed):
    root = new_case(db_session)
    entry = db_session.get(AtlasEntry, root["id"])
    value = json.loads(entry.content)
    if isinstance(changed, list):
        value = changed
    else:
        value.update(changed)
    entry.content = json.dumps(value)
    db_session.commit()
    with pytest.raises(ValueError):
        research.dossier(db_session, root["id"])
