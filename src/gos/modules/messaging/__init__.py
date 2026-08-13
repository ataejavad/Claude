"""Messaging: direct and group conversations, voice and video calls — backed
by a self-hosted Matrix homeserver (Synapse) rather than a GOS-owned domain
model (ADR-0009).

Built on identity (Phase 1) for authentication, exactly like before, but the
module's own responsibility has shrunk to one thing: bridging an
authenticated GOS actor into a Matrix session
(`application/use_cases.py::ProvisionMatrixSession`, exposed as
`POST /messaging/session`). Room membership, message history, typing
indicators, presence and call signaling are Matrix's job now, negotiated
directly between the frontend (`matrix-js-sdk`) and Synapse — this module
has no database of its own and publishes no domain events.
"""
