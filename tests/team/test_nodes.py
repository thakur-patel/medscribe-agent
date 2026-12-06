"""The node catalogue must match the compiled graph, so a manifest built from it is true."""

from __future__ import annotations

from medscribe.agents.team.nodes import TEAM_NODES
from tests.team.test_team_graph import build


def test_catalogue_matches_the_compiled_graph():
    graph, _ = build()
    drawn = graph.get_graph()
    node_ids = {n for n in drawn.nodes if not n.startswith("__")}
    assert node_ids == {n["id"] for n in TEAM_NODES}
    edges = {(e.source, e.target) for e in drawn.edges if e.source != "__start__"}
    catalogue = {(n["id"], t) for n in TEAM_NODES for t in n["edges"]}
    catalogue.add(("doctor_approval_gate", "__end__"))
    catalogue.add(("merge", "__end__"))  # merge failed -> end
    assert edges == catalogue


def test_every_node_has_the_documented_fields():
    for n in TEAM_NODES:
        assert set(n) == {"id", "title", "kind", "owner", "description", "reads", "writes", "edges"}
        assert n["kind"] in {"model", "bounded_agent", "code", "human"}
        assert n["description"].strip()
