"""Request and response schemas."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field


class StartDirectConversationRequest(BaseModel):
    user_id: UUID


class StartGroupConversationRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    participant_ids: list[UUID] = Field(default_factory=list)


class AddParticipantRequest(BaseModel):
    user_id: UUID


class SendMessageRequest(BaseModel):
    body: str = Field(min_length=1, max_length=8_000)


class ConversationResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    kind: str
    title: str
    created_by: UUID
    participant_ids: list[UUID]


class MessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    sender_id: UUID
    body: str
