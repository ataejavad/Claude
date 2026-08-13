"""Messaging: direct and group conversations, delivered in real time.

Built on identity (Phase 1) for authentication — every route requires a real
authenticated actor — but authorization here is membership-based rather than
RBAC-based: whether you may read or post in a conversation is decided by
whether you are a participant in it, not by a granted permission string. A
chat feature modelled as `messaging.read`/`messaging.write` permission grants
would mean every tenant admin has to explicitly provision access to every
conversation, which is backwards for something as ordinary as messaging
coworkers — membership is the natural authorization boundary here, the same
way it is in the products this is modelled after.
"""
