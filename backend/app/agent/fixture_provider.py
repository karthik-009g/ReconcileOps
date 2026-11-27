"""Scripted offline calls dispatched through the real registry; never live."""
from dataclasses import dataclass


@dataclass(frozen=True)
class FixtureCall:
    tool: str
    arguments: dict


def execute_fixture(registry,calls):
    if registry.manifest.arm!="FIXTURE":
        raise ValueError("fixture arm required")
    return [registry.call(call.tool,call.arguments) for call in calls]
