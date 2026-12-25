"""UI12-P8: a renewed Opex line never asks the user to sign the previous term's contract."""
from app.spend import workflow


def test_renewed_line_asks_for_its_own_contract():
    old = {"id": 1, "code": "HD-OLD", "status": "final", "versions": 1, "payments": []}
    facts = {"status": "active", "contracts": [old], "inheritedFrom": "OPX-OLD", "budget": 10, "scheduled": 0, "proposalList": [], "quotes": []}
    assert workflow.steps("opex", facts)["next"] == {"label": "Tạo hợp đồng", "action": "ct-new", "code": None, "role": "editor"}
    # its own unsigned contract still leads to signing that contract
    own = workflow.steps("opex", {**facts, "inheritedFrom": None})["next"]
    assert own["action"] == "ct-goto" and own["code"] == "HD-OLD"
