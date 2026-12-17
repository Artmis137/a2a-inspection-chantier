"""Non-régression : le score de l'extracteur par règles ne doit jamais baisser.

Si une modification améliore le score, relever ces seuils dans le même commit.
"""

from agent_to_agent.evaluation import DEFAULT_DATASET, evaluate, load_cases
from agent_to_agent.extraction import RuleBasedExtractor

BASELINE = {"category": 0.90, "severity": 0.86, "element": 0.93, "location": 0.90}


def test_rule_based_extractor_does_not_regress_on_reference_dataset():
    result = evaluate(RuleBasedExtractor(), load_cases(DEFAULT_DATASET))
    for field, minimum in BASELINE.items():
        assert result.accuracy(field) >= minimum, f"{field}: {result.accuracy(field):.1%} < {minimum:.0%}"


def test_clean_notes_are_all_correct():
    """Les cas « B » (notes propres) doivent tous passer ; les cas « D » (dictées) sont la cible du LLM."""
    result = evaluate(RuleBasedExtractor(), load_cases(DEFAULT_DATASET))
    assert not [m for m in result.mismatches if m.case_id.startswith("B")]
