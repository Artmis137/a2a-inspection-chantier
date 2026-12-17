import random

from agent_to_agent.simulation import generate_campaign, simulate, summarize


def test_same_seed_produces_same_campaigns():
    a = [generate_campaign(random.Random(7), i) for i in range(3)]
    b = [generate_campaign(random.Random(7), i) for i in range(3)]
    assert a == b


async def test_in_memory_simulation_completes_every_campaign(tmp_path):
    rng = random.Random(1)
    campaigns = [generate_campaign(rng, i) for i in range(5)]
    results, total = await simulate(campaigns, concurrency=3, agent_url=None, out_dir=tmp_path)
    summary = summarize(results, total)
    assert summary["reussies"] == 5
    assert summary["observations_total"] == sum(c.notes.count("\n") + 1 for c in campaigns)
    assert {p.name for p in tmp_path.iterdir()} == {"inspection.json", "rapport.md", "inspection.xlsx"}
