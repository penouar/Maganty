"""Approval gate: sits between the orchestrator and the two tools that cannot be undone.
The agent can only ask; the gate records the decision and only then lets the tool run.
Data rule (System Design section 7): an action without an approval row cannot be run."""
from sqlalchemy.ext.asyncio import AsyncSession

from .. import clock
from ..models import Action, ActionStatus, Approval, ApprovalDecision, ApprovalMethod


class NotApproved(Exception):
    pass


async def record(session: AsyncSession, action: Action, method: ApprovalMethod, decision: ApprovalDecision) -> Approval:
    if action.approval is not None:
        raise ValueError("this action already has an approval (exactly one per action)")
    ap = Approval(action_id=action.action_id, method=method, decision=decision, time=clock.now())
    session.add(ap)
    action.approval = ap
    if decision == ApprovalDecision.no:
        action.status = ActionStatus.declined
    elif decision == ApprovalDecision.cancelled:
        action.status = ActionStatus.cancelled
    await session.flush()
    return ap


def require_yes(action: Action) -> None:
    ap = action.approval
    if ap is None or ap.decision != ApprovalDecision.yes:
        raise NotApproved(f"action {action.action_id} ({action.tool.value}) has no 'yes' approval")
