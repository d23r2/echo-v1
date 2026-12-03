"""Request-scoped trusted preparation using Echo's existing serializers.

This is ephemeral plumbing, not retrieval, a cache, a registry or a new persona.
Nothing here calls a model or serializes private prompt text to an API response.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app import schemas
from app.config import get_settings
from app.models import Conversation
from app.services import identity_context, identity_runtime, persona_service
from app.services.intent_classifier import IntentClassification, classify_intent


@dataclass(frozen=True, repr=False)
class TurnContext:
    intent: IntentClassification
    identity_snapshot: identity_runtime.RuntimeIdentitySnapshot | None
    identity_brief: identity_context.IdentityBrief | None
    resolved_persona: persona_service.ResolvedPersona | None
    persona_brief: persona_service.PersonaBrief | None

    @property
    def identity_context(self) -> str | None:
        return self.identity_brief.prompt_text if self.identity_brief else None

    @property
    def persona_context(self) -> str | None:
        return self.persona_brief.prompt_text if self.persona_brief else None


def prepare_turn_context(
    db: Session,
    request: schemas.ContextRequest,
    *,
    intent: IntentClassification | None = None,
    identity_context_type: str | None = None,
    persona_context_type: str | None = None,
    conversation: Conversation | None = None,
    resolved_persona: persona_service.ResolvedPersona | None = None,
) -> TurnContext:
    intent = intent or classify_intent(request.user_message, request.conversation_id, request.project_id)
    snapshot = identity_runtime.get_active_identity_snapshot(db)
    brief = identity_context.build_identity_brief(snapshot, identity_context_type or intent.intent) if snapshot else None
    persona = None
    persona_brief = None
    if get_settings().persona_engine_v2_enabled:
        persona = resolved_persona or persona_service.resolve_persona(
            db, request.user_message, tester_id=request.tester_id,
            context_type=persona_context_type or intent.intent,
            conversation=conversation, conversation_id=request.conversation_id,
            project_id=request.project_id,
        )
        persona_brief = persona_service.build_persona_brief(persona)
    return TurnContext(intent, snapshot, brief, persona, persona_brief)
