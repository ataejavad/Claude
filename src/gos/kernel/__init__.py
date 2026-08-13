"""The GOS Kernel.

The kernel provides the capabilities and contracts every module builds on:
configuration, errors, logging, execution context, dependency wiring, events,
and the domain primitives. It knows nothing about any specific business domain,
and it depends on no infrastructure implementation (Golden Rule 1).
"""
