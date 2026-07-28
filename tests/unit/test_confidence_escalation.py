"""The confidence gate is deterministic code, not an LLM guess (hybrid execution).
Below threshold -> escalate; at/above -> answer."""
import pytest

from app.agents.support_graph import _decide_node


@pytest.mark.parametrize(
    "confidence,threshold,expected",
    [
        (0.9, 0.35, "answer"),
        (0.35, 0.35, "answer"),
        (0.3499, 0.35, "escalate"),
        (0.0, 0.35, "escalate"),
    ],
)
def test_decide_is_deterministic(confidence, threshold, expected):
    state = _decide_node({"confidence": confidence, "threshold": threshold})
    assert state["decision"] == expected
