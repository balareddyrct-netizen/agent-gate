"""Assertion engine package."""

from agentgate.assertions.base import AssertionPlugin
from agentgate.assertions.registry import (
    AssertionRegistry,
    evaluate_trace,
    validate_assertion_specs,
)

__all__ = [
    "AssertionPlugin",
    "AssertionRegistry",
    "evaluate_trace",
    "validate_assertion_specs",
]
