
import logging
from typing import Any
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

logger = logging.getLogger(__name__)


def create_research(
    conn: Connection,
    user_id: UUID,
    research_data: dict[str, Any],
) -> dict[str, Any]:
    """Insert a research record for the authenticated user."""

    query = """
        INSERT INTO investment_research_notes (
            user_id,
            ticker_symbol,
            asset_name,
            asset_class,
            sentiment,
            summary,
            research_source
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING
            id,
            user_id,
            ticker_symbol,
            asset_name,
            asset_class,
            sentiment,
            summary,
            research_source,
            researched_at;
    """

    research_source = research_data.get("research_source")

    json_source = (
        Jsonb(research_source)
        if research_source is not None
        else None
    )

    params = (
        user_id,
        research_data["ticker_symbol"],
        research_data.get("asset_name"),
        research_data["asset_class"],
        research_data["sentiment"],
        research_data["summary"],
        json_source,
    )

    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, params)
        result = cursor.fetchone()

    if result is None:
        raise RuntimeError("Research record creation returned no result.")

    return result


def get_research(
    conn: Connection,
    research_id: UUID,
    user_id: UUID,
) -> dict[str, Any] | None:
    """Retrieve one research record owned by the user."""

    query = """
        SELECT
            id,
            user_id,
            ticker_symbol,
            asset_name,
            asset_class,
            sentiment,
            summary,
            research_source,
            researched_at
        FROM investment_research_notes
        WHERE id = %s
          AND user_id = %s;
    """

    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, (research_id, user_id))
        return cursor.fetchone()


def list_research(
    conn: Connection,
    user_id: UUID,
    filters: dict[str, Any],
) -> tuple[list[dict[str, Any]], int]:
    """List the user's research records with filters and pagination."""

    conditions = ["user_id = %s"]
    params: list[Any] = [user_id]

    if filters.get("ticker_symbol") is not None:
        conditions.append("ticker_symbol = %s")
        params.append(filters["ticker_symbol"])

    if filters.get("asset_class") is not None:
        conditions.append("asset_class = %s")
        params.append(filters["asset_class"])

    if filters.get("sentiment") is not None:
        conditions.append("sentiment = %s")
        params.append(filters["sentiment"])

    if filters.get("start_date") is not None:
        conditions.append("researched_at >= %s")
        params.append(filters["start_date"])

    if filters.get("end_date") is not None:
        conditions.append("researched_at <= %s")
        params.append(filters["end_date"])

    where_clause = " AND ".join(conditions)

    count_query = f"""
        SELECT COUNT(*) AS total
        FROM investment_research_notes
        WHERE {where_clause};
    """

    page = filters["page"]
    page_size = filters["page_size"]
    offset = (page - 1) * page_size

    list_query = f"""
        SELECT
            id,
            user_id,
            ticker_symbol,
            asset_name,
            asset_class,
            sentiment,
            summary,
            research_source,
            researched_at
        FROM investment_research_notes
        WHERE {where_clause}
        ORDER BY researched_at DESC, id DESC
        LIMIT %s OFFSET %s;
    """

    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(count_query, tuple(params))
        total = cursor.fetchone()["total"]

        cursor.execute(
            list_query,
            tuple(params + [page_size, offset]),
        )
        records = cursor.fetchall()

    return records, total
