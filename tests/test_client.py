from agent_to_agent.client import restore_ints


def test_restore_ints_turns_whole_floats_back_into_ints_recursively():
    data = {"summary": {"critique": 1.0}, "measures": [{"value": 0.4}, {"value": 20.0}]}
    assert restore_ints(data) == {"summary": {"critique": 1}, "measures": [{"value": 0.4}, {"value": 20}]}
