
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from psycopg import Connection

from app.db.connection import get_db_connection

# IMPORTANT:
# Use the exact same get_current_user import used in your
# existing accounts router. Do not create a second auth dependency.
from app.core.authorization import PermissionCode, require_permissions
from app.core.dependencies import get_current_user

from app.modules.auth.schema import UserResponse
from app.modules.goals.schema import (
    GoalCreate,
    GoalUpdate,
    GoalResponse,
    ContributionCreate,
    ContributionResponse,
)
from app.modules.goals.service import GoalService


router = APIRouter(
    prefix="/goals",
    tags=["Financial Goals"],
)

service = GoalService()


# ---------------------------------------------------------
# CREATE GOAL
# ---------------------------------------------------------

@router.post(
    "",
    response_model=GoalResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permissions(PermissionCode.GOAL_CREATE))],
)
def create_goal(
    payload: GoalCreate,
    conn: Annotated[Connection, Depends(get_db_connection)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
):
    return service.create_goal(
        conn,
        current_user.id,
        payload,
    )


# ---------------------------------------------------------
# LIST GOALS
# ---------------------------------------------------------

@router.get(
    "",
    response_model=list[GoalResponse],
    dependencies=[Depends(require_permissions(PermissionCode.GOAL_READ))],
)
def list_goals(
    conn: Annotated[Connection, Depends(get_db_connection)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return service.list_goals(
        conn,
        current_user.id,
        limit,
        offset,
    )


# ---------------------------------------------------------
# GET SINGLE GOAL
# ---------------------------------------------------------

@router.get(
    "/{goal_id}",
    response_model=GoalResponse,
    dependencies=[Depends(require_permissions(PermissionCode.GOAL_READ))],
)
def get_goal(
    goal_id: UUID,
    conn: Annotated[Connection, Depends(get_db_connection)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
):
    return service.get_goal(
        conn,
        current_user.id,
        goal_id,
    )


# ---------------------------------------------------------
# UPDATE GOAL
# ---------------------------------------------------------

@router.patch(
    "/{goal_id}",
    response_model=GoalResponse,
    dependencies=[Depends(require_permissions(PermissionCode.GOAL_UPDATE))],
)
def update_goal(
    goal_id: UUID,
    payload: GoalUpdate,
    conn: Annotated[Connection, Depends(get_db_connection)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
):
    return service.update_goal(
        conn,
        current_user.id,
        goal_id,
        payload,
    )


# ---------------------------------------------------------
# DELETE GOAL
# ---------------------------------------------------------

@router.delete(
    "/{goal_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permissions(PermissionCode.GOAL_DELETE))],
)
def delete_goal(
    goal_id: UUID,
    conn: Annotated[Connection, Depends(get_db_connection)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
):
    service.delete_goal(
        conn,
        current_user.id,
        goal_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------
# ADD CONTRIBUTION
# ---------------------------------------------------------

@router.post(
    "/{goal_id}/contributions",
    response_model=ContributionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permissions(PermissionCode.GOAL_CREATE))],
)
def add_contribution(
    goal_id: UUID,
    payload: ContributionCreate,
    conn: Annotated[Connection, Depends(get_db_connection)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
):
    return service.add_contribution(
        conn,
        current_user.id,
        goal_id,
        payload,
    )


# ---------------------------------------------------------
# LIST CONTRIBUTIONS
# ---------------------------------------------------------

@router.get(
    "/{goal_id}/contributions",
    response_model=list[ContributionResponse],
    dependencies=[Depends(require_permissions(PermissionCode.GOAL_READ))],
)
def list_contributions(
    goal_id: UUID,
    conn: Annotated[Connection, Depends(get_db_connection)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return service.list_contributions(
        conn,
        current_user.id,
        goal_id,
        limit,
        offset,
    )
