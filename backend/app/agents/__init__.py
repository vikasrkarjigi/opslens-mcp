"""Multi-agent layer for OpsLens MCP.

Five specialised agents collaborate (and challenge each other) on every
incident. Each lives in its own module and inherits from `BaseAgent`:

    data.py        DataAgent          facts from sensors, specs, maintenance
    pattern.py     PatternAgent       diagnostics + fleet incident analogues
    hypothesis.py  HypothesisAgent    2-3 grounded root causes with likelihoods
    safety.py      SafetyCriticAgent  deterministic verdict, veto authority
    synthesis.py   SynthesisAgent     report, known unknowns, gated drafts
"""
from .base import AgentContext, BaseAgent
from .data import DataAgent
from .hypothesis import HypothesisAgent
from .pattern import PatternAgent
from .safety import SafetyCriticAgent
from .synthesis import SynthesisAgent

__all__ = [
    "AgentContext",
    "BaseAgent",
    "DataAgent",
    "HypothesisAgent",
    "PatternAgent",
    "SafetyCriticAgent",
    "SynthesisAgent",
]
