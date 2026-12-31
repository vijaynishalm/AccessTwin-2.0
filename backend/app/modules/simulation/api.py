"""POST accepts a structured query only. No change is persisted."""
from fastapi import APIRouter, Depends, HTTPException

from app.modules.authentication.authorization import require_organization
from app.modules.authentication.policy import Permission
from app.modules.risk_analysis.api import scoped_snapshot
from .engine import InvalidProposal, Scenario
from .schemas import RecommendationRequest, Recommendations, Simulation, SimulationRequest

router = APIRouter(prefix="/organizations/{organization_id}", tags=["permission simulation"])


def snapshot(data=Depends(scoped_snapshot, scope="function")):
    try:
        yield data
    except InvalidProposal:
        raise HTTPException(422, "Unknown assignment, identity or unmet baseline requirement") from None


@router.post("/simulations", dependencies=[Depends(require_organization(Permission.RUN_SIMULATIONS))])
def simulate(body: SimulationRequest, data=Depends(snapshot, scope="function")) -> Simulation:
    return Scenario(data, body.required).simulate(body.changes)


@router.post("/recommendations", dependencies=[Depends(require_organization(Permission.RECOMMEND))])
def recommend(body: RecommendationRequest, data=Depends(snapshot, scope="function")) -> Recommendations:
    return Scenario(data, body.required).recommend(body.identity_id)
