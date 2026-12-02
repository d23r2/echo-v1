"""Proof that ordinary tests are model-free while semantic integration stays real."""

import socket
from pathlib import Path

import chromadb
import pytest

from app import atlas, conversation_search, models, schemas


def test_ordinary_tests_use_deterministic_embeddings(_configure_test_embeddings):
    assert _configure_test_embeddings == "deterministic"
    collection = atlas._get_collection()
    assert collection._embedding_function.name() == "echo_deterministic_test"

    collection.upsert(ids=["deterministic-proof"], documents=["offline deterministic proof"])
    result = collection.query(query_texts=["offline deterministic proof"], n_results=1)
    assert result["ids"][0] == ["deterministic-proof"]


def test_ordinary_tests_block_external_network():
    with pytest.raises(RuntimeError, match="External network is disabled"):
        socket.getaddrinfo("huggingface.co", 443)


@pytest.mark.real_embeddings
def test_real_atlas_embedding_ranks_a_paraphrase(_configure_test_embeddings, db_session):
    assert _configure_test_embeddings == "real"
    collection = atlas._get_collection()
    assert collection._embedding_function.name() == "sentence_transformer"

    relevant = atlas.create_entry(
        db_session,
        schemas.AtlasEntryCreate(
            content="When explaining technical ideas, lead with a concrete example first."
        ),
    )
    atlas.create_entry(
        db_session,
        schemas.AtlasEntryCreate(content="The garden irrigation timer runs every Tuesday."),
    )
    atlas.create_entry(
        db_session,
        schemas.AtlasEntryCreate(content="The workshop inventory contains three spare batteries."),
    )

    results = atlas.search(db_session, "What is the user's learning style?", top_k=1)
    assert results[0][0].id == relevant.id


@pytest.mark.real_embeddings
def test_real_conversation_embedding_finds_a_paraphrase(_configure_test_embeddings, db_session):
    assert _configure_test_embeddings == "real"
    collection = conversation_search._get_collection()
    assert collection._embedding_function.name() == "sentence_transformer"

    conversation = models.Conversation(title="Learning preferences")
    db_session.add(conversation)
    db_session.commit()
    message = models.Message(
        conversation_id=conversation.id,
        role="user",
        content="When explaining technical ideas, lead with a concrete example first.",
    )
    db_session.add(message)
    db_session.commit()
    db_session.refresh(message)
    conversation_search.index_message(message)

    results = conversation_search.semantic_search(db_session, "What is my learning style?", top_k=1)
    assert results
    assert results[0].message_id == message.id


@pytest.mark.real_embeddings
def test_real_and_deterministic_modes_use_separate_chroma_configuration(
    _configure_test_embeddings,
    deterministic_test_embedding_function,
):
    """Regression: both embedding modes must work sequentially in one process."""
    assert _configure_test_embeddings == "real"
    real_path = Path(atlas.get_settings().chroma_dir)
    deterministic_path = real_path.with_name("chroma_deterministic")
    assert real_path != deterministic_path

    deterministic_collection = chromadb.PersistentClient(path=str(deterministic_path)).get_or_create_collection(
        name="mixed_mode_regression",
        embedding_function=deterministic_test_embedding_function,
    )
    deterministic_collection.upsert(ids=["deterministic"], documents=["deterministic mode proof"])
    assert deterministic_collection.query(query_texts=["deterministic mode proof"], n_results=1)["ids"][0] == [
        "deterministic"
    ]

    real_collection = atlas._get_collection()
    real_collection.upsert(ids=["real"], documents=["real semantic model proof"])
    assert real_collection.query(query_texts=["real semantic model proof"], n_results=1)["ids"][0] == ["real"]
