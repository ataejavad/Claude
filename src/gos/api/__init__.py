"""The HTTP presentation layer.

Routes translate between HTTP and the application layer and do nothing else.
Business logic in a controller is a Golden Rule 2 violation, and it is the
single easiest way to make a capability unavailable to the API's other
consumers — mobile clients, external systems, automation, and AI agents all
enter through this same layer (Principle 7).
"""
