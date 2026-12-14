
from typing import Any
from uuid import UUID, uuid4
from decimal import Decimal

from psycopg import Connection

from app.core.db_helpers import (
    execute_delete,
    fetch_all_dicts,
    fetch_one_dict,
    fetch_count,
)
from app.modules.goals.schema import GoalCreate, ContributionCreate


GOAL_COLUMNS = (
    "id, user_id, title, description, target_amount, current_amount, "
    "monthly_contribution, target_date, priority, status, created_at"
)

CONTRIBUTION_COLUMNS = (
    "id, goal_id, amount, contribution_date, created_at"
)

UPDATABLE_GOAL_COLUMNS = frozenset(
    {
        "title",
        "description",
        "target_amount",
        "monthly_contribution",
        "target_date",
        "priority",
        "status",
    }
)


class GoalRepository:
    """Raw Psycopg SQL repository for financial goals."""

    def create(
        self,
        conn: Connection,
        user_id: UUID,
        data: GoalCreate,
    ) -> dict[str, Any]:
        """Create a financial goal."""
        row = fetch_one_dict(
            conn,
            f"""
            INSERT INTO financial_goals (
                id,
                user_id,
                title,
                description,
                target_amount,
                monthly_contribution,
                target_date,
                priority,
                status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING {GOAL_COLUMNS}
            """,
            (
                uuid4(),
                user_id,
                data.title,
                data.description,
                data.target_amount,
                data.monthly_contribution,
                data.target_date,
                data.priority,
                data.status,
            ),
        )

        assert row is not None
        return row

    def get_by_id_and_user(
        self,
        conn: Connection,
        goal_id: UUID,
        user_id: UUID,
    ) -> dict[str, Any] | None:
        """Retrieve a goal belonging to a specific user."""
        return fetch_one_dict(
            conn,
            f"""
            SELECT {GOAL_COLUMNS}
            FROM financial_goals
            WHERE id = %s AND user_id = %s
            """,
            (goal_id, user_id),
        )

    def get_by_id_and_user_for_update(
        self,
        conn: Connection,
        goal_id: UUID,
        user_id: UUID,
    ) -> dict[str, Any] | None:
        """Retrieve and lock a goal row for a progress operation."""
        return fetch_one_dict(
            conn,
            f"""
            SELECT {GOAL_COLUMNS}
            FROM financial_goals
            WHERE id = %s AND user_id = %s
            FOR UPDATE
            """,
            (goal_id, user_id),
        )

    def list_by_user(
    self,
    conn: Connection,
    user_id: UUID,
    limit: int = 20,
    offset: int = 0,
    ) -> list[dict[str, Any]]:
        """List financial goals belonging to a user with pagination."""
        return fetch_all_dicts(
        conn,
        f"""
        SELECT {GOAL_COLUMNS}
        FROM financial_goals
        WHERE user_id = %s
        ORDER BY created_at DESC
        LIMIT %s OFFSET %s
        """,
        (user_id, limit, offset),
    )

    def update(
        self,
        conn: Connection,
        goal_id: UUID,
        user_id: UUID,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Partially update a financial goal."""
        from app.core.db_helpers import build_update_parts
        from psycopg import sql

        assignments, values = build_update_parts(
            updates,
            UPDATABLE_GOAL_COLUMNS,
        )

        if not assignments:
            return self.get_by_id_and_user(conn, goal_id, user_id)

        query = sql.SQL(
            "UPDATE financial_goals SET {fields} "
            "WHERE id = %s AND user_id = %s "
            "RETURNING " + GOAL_COLUMNS
        ).format(
            fields=sql.SQL(", ").join(assignments)
        )

        return fetch_one_dict(
            conn,
            query,
            (*values, goal_id, user_id),
        )

    def has_contributions(
        self,
        conn: Connection,
        goal_id: UUID,
    ) -> bool:
        """Check whether a goal has contribution history."""
        total = fetch_count(
            conn,
            """
            SELECT COUNT(*) AS total
            FROM goal_contributions
            WHERE goal_id = %s
            """,
            (goal_id,),
        )
        return total > 0

    def delete(
        self,
        conn: Connection,
        goal_id: UUID,
        user_id: UUID,
    ) -> bool:
        """Delete a goal only when it has no contribution records."""
        return execute_delete(
            conn,
            """
            DELETE FROM financial_goals AS g
            WHERE g.id = %s
              AND g.user_id = %s
              AND NOT EXISTS (
                  SELECT 1
                  FROM goal_contributions AS gc
                  WHERE gc.goal_id = g.id
              )
            """,
            (goal_id, user_id),
        )

    def get_total_contributed(
    self,
    conn: Connection,
    goal_id: UUID,
    ) -> Decimal:
        """Calculate the total amount contributed towards a goal."""
        row = fetch_one_dict(
            conn,
            """
            SELECT COALESCE(SUM(amount), 0) AS total_contributed
            FROM goal_contributions
            WHERE goal_id = %s
            """,
            (goal_id,),
        )

        if row is None:
            return Decimal("0.00")

        return Decimal(str(row["total_contributed"]))

    def create_contribution(
        self,
        conn: Connection,
        goal_id: UUID,
        data: ContributionCreate,
    ) -> dict[str, Any]:
        """Insert a contribution record."""
        row = fetch_one_dict(
            conn,
            f"""
            INSERT INTO goal_contributions (
                id,
                goal_id,
                amount,
                contribution_date
            )
            VALUES (%s, %s, %s, %s)
            RETURNING {CONTRIBUTION_COLUMNS}
            """,
            (
                uuid4(),
                goal_id,
                data.amount,
                data.contribution_date,
            ),
        )

        assert row is not None
        return row

    def update_progress(
        self,
        conn: Connection,
        goal_id: UUID,
        contribution_amount: Any,
    ) -> dict[str, Any] | None:
        """
        Increment current_amount and automatically complete
        the goal when the target is reached.
        """
        return fetch_one_dict(
            conn,
            f"""
            UPDATE financial_goals
            SET
                current_amount = current_amount + %s,
                status = CASE
                    WHEN current_amount + %s >= target_amount
                    THEN 'completed'
                    ELSE status
                END
            WHERE id = %s
            RETURNING {GOAL_COLUMNS}
            """,
            (
                contribution_amount,
                contribution_amount,
                goal_id,
            ),
        )

    def list_contributions(
    self,
    conn: Connection,
    goal_id: UUID,
    user_id: UUID,
    limit: int = 20,
    offset: int = 0,
    ) -> list[dict[str, Any]]:
        """List contribution history for a user's goal with pagination."""
        return fetch_all_dicts(
        conn,
        """
        SELECT
            gc.id,
            gc.goal_id,
            gc.amount,
            gc.contribution_date,
            gc.created_at
        FROM goal_contributions AS gc
        INNER JOIN financial_goals AS g
            ON g.id = gc.goal_id
        WHERE gc.goal_id = %s
          AND g.user_id = %s
        ORDER BY gc.contribution_date DESC
        LIMIT %s OFFSET %s
        """,
        (goal_id, user_id, limit, offset),
    )