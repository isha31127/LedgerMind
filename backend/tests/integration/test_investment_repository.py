
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.modules.investments.repository import (
    get_research,
    list_research,
)


def test_get_research_checks_user_ownership():
    user_id = uuid4()
    research_id = uuid4()

    conn = MagicMock()
    cursor = MagicMock()
    cursor.fetchone.return_value = None

    context = MagicMock()
    context.__enter__.return_value = cursor
    conn.cursor.return_value = context

    result = get_research(
        conn=conn,
        research_id=research_id,
        user_id=user_id,
    )

    assert result is None

    executed_query, params = cursor.execute.call_args.args

    assert "WHERE id = %s" in executed_query
    assert "AND user_id = %s" in executed_query
    assert params == (research_id, user_id)


def test_list_research_scopes_records_to_user():
    user_id = uuid4()

    conn = MagicMock()
    cursor = MagicMock()
    cursor.fetchone.return_value = {"total": 0}
    cursor.fetchall.return_value = []

    context = MagicMock()
    context.__enter__.return_value = cursor
    conn.cursor.return_value = context

    records, total = list_research(
        conn=conn,
        user_id=user_id,
        filters={
            "page": 1,
            "page_size": 20,
            "ticker_symbol": None,
            "asset_class": None,
            "sentiment": None,
            "start_date": None,
            "end_date": None,
        },
    )

    assert records == []
    assert total == 0

    count_query, count_params = cursor.execute.call_args_list[0].args

    assert "user_id = %s" in count_query
    assert count_params == (user_id,)
