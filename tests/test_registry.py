from shopper.registry import discover_agents


def test_default_agents_are_discovered_from_modules():
    agents = discover_agents()
    slugs = {agent.slug for agent in agents}
    assert {"mom", "bestie"}.issubset(slugs)
