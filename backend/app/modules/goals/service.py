
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

import psycopg
from psycopg import Connection

from app.core.exceptions import (
    AppError,
    BusinessValidationError,
    ConflictError,
    ResourceNotFoundError,
)
from app.core.db_helpers import map_psycopg_error

from app.modules.audit.service import AuditService
from app.modules.goals.repository import GoalRepository
from app.modules.goals.schema import (
    GoalCreate,
    GoalUpdate,
    GoalResponse,
    ContributionCreate,
    ContributionResponse,
)


class GoalService:
    def __init__(
        self,
        repository: GoalRepository | None = None,
        audit_service: AuditService | None = None,
    ):
        self._repo = repository or GoalRepository()
        self._audit = audit_service or AuditService()

    def _build_goal_response(
        self,
        conn: Connection,
        goal: dict,
    ) -> GoalResponse:
        """Build a goal response with calculated progress information."""

        target_amount = Decimal(str(goal["target_amount"]))

        total_contributed = self._repo.get_total_contributed(
            conn,
            goal["id"],
        )

        remaining_amount = max(
            target_amount - total_contributed,
            Decimal("0.00"),
        )

        completion_percentage = (
            total_contributed / target_amount * Decimal("100")
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

        completion_percentage = min(
            completion_percentage,
            Decimal("100.00"),
        )

        response_data = {
            **goal,
            "total_contributed": total_contributed,
            "remaining_amount": remaining_amount,
            "completion_percentage": completion_percentage,
        }

        return GoalResponse.model_validate(response_data)

    # ---------------------------------------------------------
    # CREATE GOAL
    # ---------------------------------------------------------

    def create_goal(
        self,
        conn: Connection,
        user_id: UUID,
        payload: GoalCreate,
    ) -> GoalResponse:

        if payload.target_amount <= 0:
            raise BusinessValidationError(
                "Target amount must be greater than zero."
            )

        if payload.monthly_contribution < 0:
            raise BusinessValidationError(
                "Monthly contribution cannot be negative."
            )

        try:
            row = self._repo.create(conn, user_id, payload)
            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="GOAL_CREATED",
                resource_type="FINANCIAL_GOAL",
                resource_id=row["id"],
                metadata={"priority": row["priority"], "status": row["status"]},
            )
            conn.commit()

            return self._build_goal_response(conn, row)

        except AppError:
            conn.rollback()
            raise

        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(
                exc,
                conflict_detail="Could not create the financial goal.",
            ) from None

    # ---------------------------------------------------------
    # GET SINGLE GOAL
    # ---------------------------------------------------------

    def get_goal(
        self,
        conn: Connection,
        user_id: UUID,
        goal_id: UUID,
    ) -> GoalResponse:

        try:
            row = self._repo.get_by_id_and_user(
                conn,
                goal_id,
                user_id,
            )

            if row is None:
                raise ResourceNotFoundError("Financial goal not found.")

            return self._build_goal_response(conn, row)

        except AppError:
            raise

        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None

    # ---------------------------------------------------------
    # LIST GOALS
    # ---------------------------------------------------------

    def list_goals(
        self,
        conn: Connection,
        user_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> list[GoalResponse]:

        try:
            rows = self._repo.list_by_user(
                conn,
                user_id,
                limit,
                offset,
            )

            return [
            self._build_goal_response(conn, row)
            for row in rows
            ]

        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None

    # ---------------------------------------------------------
    # UPDATE GOAL
    # ---------------------------------------------------------

    def update_goal(
        self,
        conn: Connection,
        user_id: UUID,
        goal_id: UUID,
        payload: GoalUpdate,
    ) -> GoalResponse:

        updates = payload.model_dump(exclude_unset=True)

        if not updates:
            raise BusinessValidationError(
                "At least one field must be provided for an update."
            )

        if "target_amount" in updates:
            if updates["target_amount"] <= 0:
                raise BusinessValidationError(
                    "Target amount must be greater than zero."
                )

        if "monthly_contribution" in updates:
            if updates["monthly_contribution"] < 0:
                raise BusinessValidationError(
                    "Monthly contribution cannot be negative."
                )

        try:
            existing = self._repo.get_by_id_and_user_for_update(
                conn,
                goal_id,
                user_id,
            )

            if existing is None:
                raise ResourceNotFoundError("Financial goal not found.")

            # Progress is managed only through contributions.
            # Never allow current_amount to be changed through PATCH.
            if "current_amount" in updates:
                raise BusinessValidationError(
                    "Current amount can only be changed through contributions."
                )

            final_target = updates.get(
                "target_amount",
                existing["target_amount"],
            )

            current_amount = existing["current_amount"]

            # A goal is completed when its current progress
            # reaches or exceeds its target.
            if final_target <= current_amount:
                updates["status"] = "completed"

            row = self._repo.update(
                conn,
                goal_id,
                user_id,
                updates,
            )

            if row is None:
                raise ResourceNotFoundError("Financial goal not found.")

            response = self._build_goal_response(conn, row)

            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="GOAL_UPDATED",
                resource_type="FINANCIAL_GOAL",
                resource_id=goal_id,
                metadata={"updated_fields": sorted(updates.keys())},
            )
            conn.commit()
            return response

        except AppError:
            conn.rollback()
            raise

        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(
                exc,
                conflict_detail="Could not update the financial goal.",
            ) from None

    # ---------------------------------------------------------
    # DELETE GOAL
    # ---------------------------------------------------------

    def delete_goal(
        self,
        conn: Connection,
        user_id: UUID,
        goal_id: UUID,
    ) -> None:

        try:
            # Lock the goal so a contribution cannot be added
            # concurrently while deletion is being checked.
            existing = self._repo.get_by_id_and_user_for_update(
                conn,
                goal_id,
                user_id,
            )

            if existing is None:
                raise ResourceNotFoundError("Financial goal not found.")

            if self._repo.has_contributions(conn, goal_id):
                raise ConflictError(
                    "Cannot delete a goal that has contribution history."
                )

            deleted = self._repo.delete(
                conn,
                goal_id,
                user_id,
            )

            if not deleted:
                raise ResourceNotFoundError("Financial goal not found.")

            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="GOAL_DELETED",
                resource_type="FINANCIAL_GOAL",
                resource_id=goal_id,
            )
            conn.commit()

        except AppError:
            conn.rollback()
            raise

        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(
                exc,
                conflict_detail="Could not delete the financial goal.",
            ) from None

    # ---------------------------------------------------------
    # ADD CONTRIBUTION
    # ---------------------------------------------------------

    def add_contribution(
        self,
        conn: Connection,
        user_id: UUID,
        goal_id: UUID,
        payload: ContributionCreate,
    ) -> ContributionResponse:

        if payload.amount <= 0:
            raise BusinessValidationError(
                "Contribution amount must be greater than zero."
            )

        try:
            # Lock the goal row to prevent concurrent contributions
            # from checking and updating stale progress.
            goal = self._repo.get_by_id_and_user_for_update(
                conn,
                goal_id,
                user_id,
            )

            if goal is None:
                raise ResourceNotFoundError("Financial goal not found.")

            status = goal["status"]

            if status == "paused":
                raise BusinessValidationError(
                    "Contributions cannot be added to a paused goal."
                )

            if status == "completed":
                raise ConflictError(
                    "Contributions cannot be added to a completed goal."
                )

            # Calculate the remaining target amount.
            remaining_amount = (
                Decimal(str(goal["target_amount"]))
                - Decimal(str(goal["current_amount"]))
            )

            if remaining_amount <= 0:
                raise ConflictError(
                    "This goal has already reached its target."
                )

            if payload.amount > remaining_amount:
                raise BusinessValidationError(
                    f"Contribution exceeds the remaining goal amount "
                    f"of {remaining_amount:.2f}."
                )

            # Both operations happen in the same transaction:
            # 1. Insert contribution history.
            # 2. Increase current_amount and check completion.
            contribution = self._repo.create_contribution(
                conn,
                goal_id,
                payload,
            )

            if contribution is None:
                raise RuntimeError("Contribution could not be created.")

            updated_goal = self._repo.update_progress(
                conn,
                goal_id,
                payload.amount,
            )

            if updated_goal is None:
                raise RuntimeError("Goal progress could not be updated.")

            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="GOAL_CONTRIBUTION_ADDED",
                resource_type="GOAL_CONTRIBUTION",
                resource_id=contribution["id"],
                metadata={"goal_id": str(goal_id)},
            )
            conn.commit()

            return ContributionResponse.model_validate(contribution)

        except AppError:
            conn.rollback()
            raise

        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(
                exc,
                conflict_detail="Could not add the goal contribution.",
            ) from None

    # ---------------------------------------------------------
    # LIST CONTRIBUTIONS
    # ---------------------------------------------------------

    def list_contributions(
        self,
        conn: Connection,
        user_id: UUID,
        goal_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> list[ContributionResponse]:

        try:
            goal = self._repo.get_by_id_and_user(
                conn,
                goal_id,
                user_id,
            )

            if goal is None:
                raise ResourceNotFoundError("Financial goal not found.")

            rows = self._repo.list_contributions(
                conn,
                goal_id,
                user_id,
                limit,
                offset,
            )

            return [
                ContributionResponse.model_validate(row)
                for row in rows
            ]

        except AppError:
            raise

        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None
