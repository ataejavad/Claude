"""Business modules.

Each module is a self-contained capability implementing `kernel.modules.Module`,
with its own `domain/`, `application/`, `infrastructure/` and `presentation/`
layers. Modules are added to `bootstrap.default_modules()`; the kernel never
imports one.

Empty until Phase 1 adds `identity`.
"""
