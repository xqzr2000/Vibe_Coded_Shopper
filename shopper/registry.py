from __future__ import annotations

import importlib
import pkgutil

from shopper.agent import ShopperAgent


class AgentRegistryError(RuntimeError):
    """Raised when an agent module is invalid."""


def discover_agents(package_name: str = "agents") -> list[ShopperAgent]:
    package = importlib.import_module(package_name)
    if not hasattr(package, "__path__"):
        raise AgentRegistryError(f"{package_name!r} is not a package.")

    agents: list[ShopperAgent] = []
    seen_slugs: set[str] = set()

    for module_info in sorted(pkgutil.iter_modules(package.__path__), key=lambda x: x.name):
        if module_info.name.startswith("_"):
            continue

        module = importlib.import_module(f"{package_name}.{module_info.name}")
        candidate = getattr(module, "AGENT", None)
        if candidate is None:
            continue
        if not isinstance(candidate, ShopperAgent):
            raise AgentRegistryError(
                f"{package_name}.{module_info.name}.AGENT must be a ShopperAgent instance."
            )
        if candidate.slug in seen_slugs:
            raise AgentRegistryError(f"Duplicate agent slug: {candidate.slug}")

        seen_slugs.add(candidate.slug)
        agents.append(candidate)

    if not agents:
        raise AgentRegistryError(f"No agents found in the {package_name!r} package.")
    return agents
