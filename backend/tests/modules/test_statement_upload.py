from datetime import UTC, datetime
import io
import logging
import os
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4
import zipfile

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://test_user:test_pass@localhost:5432/ledgermind_test",
)
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-jwt-secret-key-at-least-32-bytes-long",
)

from app.core.exceptions import ForbiddenOperationError, register_exception_handlers
from app.core.security import create_access_token
from app.db.connection import get_db_connection
from app.modules.statements.router import (
    get_statement_service,
    router as statements_router,
)
from app.modules.statements.service import LocalStatementStorage, StatementService
from tests.modules.conftest import FakeConnection

CSV_MIME = "text/csv"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PDF_MIME = "application/pdf"


def _auth_user_row(user_id: UUID | None = None) -> dict:
    return {
        "id": user_id or uuid4(),
        "full_name": "Suhani Sagar",
        "email": "suhani@example.com",
        "created_at": datetime.now(UTC),
    }


def _build_valid_xlsx_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("xl/workbook.xml", "<workbook></workbook>")
    return buf.getvalue()


def _build_plain_zip_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w") as zf:
        zf.writestr("readme.txt", "not an xlsx workbook")
    return buf.getvalue()


def _statement_row(
    *,
    statement_id: UUID,
    user_id: UUID,
    file_name: str,
    file_type: str,
    file_path: str | None = None,
    account_id: UUID | None = None,
    upload_status: str = "VALIDATED",
    total_transactions: int = 0,
) -> dict:
    row = {
        "id": statement_id,
        "user_id": user_id,
        "account_id": account_id,
        "file_name": file_name,
        "file_type": file_type,
        "upload_status": upload_status,
        "total_transactions": total_transactions,
        "uploaded_at": datetime.now(UTC),
    }
    if file_path is not None:
        row["file_path"] = file_path
    return row


def _build_statement_test_app() -> FastAPI:
    test_app = FastAPI()
    register_exception_handlers(test_app)
    test_app.include_router(statements_router, prefix="/api/v1")
    return test_app


@pytest.fixture()
def upload_client(tmp_path: Path):
    conn = FakeConnection()
    storage = LocalStatementStorage(base_dir=tmp_path)
    service = StatementService(storage=storage, max_file_size_bytes=1024)
    test_app = _build_statement_test_app()

    def _override_db():
        yield conn

    test_app.dependency_overrides[get_db_connection] = _override_db
    test_app.dependency_overrides[get_statement_service] = lambda: service
    try:
        with TestClient(test_app) as client:
            yield client, conn, tmp_path
    finally:
        test_app.dependency_overrides.clear()


def test_statement_upload_route_registered_in_openapi() -> None:
    test_app = _build_statement_test_app()
    with TestClient(test_app) as client:
        resp = client.get("/openapi.json")
    assert resp.status_code == 200
    paths = resp.json()["paths"]
    assert "/api/v1/statements/upload" in paths
    assert "post" in paths["/api/v1/statements/upload"]
    assert "/api/v1/statements" in paths
    assert "get" in paths["/api/v1/statements"]
    assert "/api/v1/statements/{statement_upload_id}" in paths
    assert "get" in paths["/api/v1/statements/{statement_upload_id}"]
    assert "/api/v1/statements/{statement_upload_id}/status" in paths
    assert "patch" in paths["/api/v1/statements/{statement_upload_id}/status"]


def test_upload_requires_authentication(upload_client) -> None:
    client, _conn, _tmp = upload_client
    resp = client.post(
        "/api/v1/statements/upload",
        files={"file": ("statement.csv", b"date,amount\n2026-01-01,100.00\n", CSV_MIME)},
    )
    assert resp.status_code == 401


def test_upload_missing_file_returns_400(upload_client) -> None:
    client, conn, _tmp = upload_client
    user = _auth_user_row()
    conn.side_effects = [user]
    token = create_access_token(str(user["id"]))

    resp = client.post(
        "/api/v1/statements/upload",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "Statement file is required."


def test_upload_valid_csv_persists_file_and_metadata(upload_client, caplog) -> None:
    client, conn, tmp_path = upload_client
    user = _auth_user_row()
    token = create_access_token(str(user["id"]))
    csv_bytes = b"date,description,amount\n2026-12-01,SECRET-ACCT-998877,150.25\n"

    def _insert_row():
        last_query = conn.executed[-1]
        statement_id = last_query.params[0]
        return _statement_row(
            statement_id=statement_id,
            user_id=user["id"],
            file_name="hdfc_dec.csv",
            file_type="CSV",
            file_path=f"{user['id']}/{statement_id}.csv",
        )

    conn.side_effects = [user, _insert_row]

    with caplog.at_level(logging.INFO):
        resp = client.post(
            "/api/v1/statements/upload",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("hdfc_dec.csv", csv_bytes, f"{CSV_MIME}; charset=utf-8")},
        )

    assert resp.status_code == 201
    body = resp.json()
    assert body["file_name"] == "hdfc_dec.csv"
    assert body["file_type"] == "CSV"
    assert body["file_size"] == len(csv_bytes)
    assert body["upload_status"] == "VALIDATED"
    assert body["total_transactions"] == 0
    assert "uploaded_at" in body
    assert body["message"]
    assert "file_path" not in body
    assert str(tmp_path) not in resp.text

    stored_files = list(tmp_path.rglob("*.csv"))
    assert len(stored_files) == 1
    assert stored_files[0].read_bytes() == csv_bytes
    assert stored_files[0].parent.name == str(user["id"])
    assert conn.committed == 1

    # Sensitive statement contents must never appear in application logs.
    assert "SECRET-ACCT-998877" not in caplog.text


def test_upload_valid_xlsx_returns_201(upload_client) -> None:
    client, conn, tmp_path = upload_client
    user = _auth_user_row()
    token = create_access_token(str(user["id"]))
    xlsx_bytes = _build_valid_xlsx_bytes()

    def _insert_row():
        statement_id = conn.executed[-1].params[0]
        return _statement_row(
            statement_id=statement_id,
            user_id=user["id"],
            file_name="bank.xlsx",
            file_type="XLSX",
            file_path=f"{user['id']}/{statement_id}.xlsx",
        )

    conn.side_effects = [user, _insert_row]

    resp = client.post(
        "/api/v1/statements/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("bank.xlsx", xlsx_bytes, XLSX_MIME)},
    )
    assert resp.status_code == 201
    assert resp.json()["file_type"] == "XLSX"
    assert resp.json()["file_size"] == len(xlsx_bytes)
    assert len(list(tmp_path.rglob("*.xlsx"))) == 1


def test_upload_valid_pdf_returns_201(upload_client) -> None:
    client, conn, tmp_path = upload_client
    user = _auth_user_row()
    token = create_access_token(str(user["id"]))
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"

    def _insert_row():
        statement_id = conn.executed[-1].params[0]
        return _statement_row(
            statement_id=statement_id,
            user_id=user["id"],
            file_name="statement.pdf",
            file_type="PDF",
            file_path=f"{user['id']}/{statement_id}.pdf",
        )

    conn.side_effects = [user, _insert_row]

    resp = client.post(
        "/api/v1/statements/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("statement.pdf", pdf_bytes, PDF_MIME)},
    )
    assert resp.status_code == 201
    assert resp.json()["file_type"] == "PDF"
    assert len(list(tmp_path.rglob("*.pdf"))) == 1


@pytest.mark.parametrize(
    ("filename", "payload", "mime", "expected_status"),
    [
        ("empty.csv", b"", CSV_MIME, 400),
        ("script.txt", b"hello", "text/plain", 415),
        ("wrong_mime.csv", b"a,b\n1,2\n", PDF_MIME, 415),
        ("fake_csv.csv", b"%PDF-1.4\nbody", CSV_MIME, 415),
        ("binary_csv.csv", b"a,b\x00,c\n", CSV_MIME, 415),
        ("bad_utf8.csv", b"\xff\xfe\x00\x01", CSV_MIME, 415),
        ("bad_utf8_text.csv", b"\xff\xfe\xfd", CSV_MIME, 400),
        ("blank_rows.csv", b"   \n  , \n", CSV_MIME, 400),
        ("fake_pdf.pdf", b"not a pdf header", PDF_MIME, 415),
        ("truncated.pdf", b"%PDF-", PDF_MIME, 400),
        ("fake_xlsx.xlsx", b"not a zip", XLSX_MIME, 415),
        ("corrupt_xlsx.xlsx", b"PK\x03\x04corrupted", XLSX_MIME, 400),
        ("plain_zip.xlsx", _build_plain_zip_bytes(), XLSX_MIME, 415),
        ("../../evil.csv", b"a,b\n1,2\n", CSV_MIME, 400),
    ],
)
def test_upload_validation_rejections(
    upload_client,
    filename: str,
    payload: bytes,
    mime: str,
    expected_status: int,
) -> None:
    client, conn, tmp_path = upload_client
    user = _auth_user_row()
    conn.side_effects = [user]
    token = create_access_token(str(user["id"]))

    resp = client.post(
        "/api/v1/statements/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": (filename, payload, mime)},
    )
    assert resp.status_code == expected_status
    assert list(tmp_path.rglob("*")) == []
    assert conn.committed == 0


def test_upload_exceeding_max_size_returns_413(upload_client) -> None:
    client, conn, tmp_path = upload_client
    user = _auth_user_row()
    conn.side_effects = [user]
    token = create_access_token(str(user["id"]))
    oversized = b"date,amount\n" + (b"2026-01-01,100.00\n" * 100)

    resp = client.post(
        "/api/v1/statements/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("big.csv", oversized, CSV_MIME)},
    )
    assert resp.status_code == 413
    assert list(tmp_path.rglob("*")) == []


def test_upload_storage_failure_returns_500_without_leaking_path(upload_client) -> None:
    client, conn, tmp_path = upload_client
    user = _auth_user_row()
    conn.side_effects = [user]
    token = create_access_token(str(user["id"]))

    with patch.object(Path, "write_bytes", side_effect=OSError("disk full")):
        resp = client.post(
            "/api/v1/statements/upload",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("statement.csv", b"a,b\n1,2\n", CSV_MIME)},
        )

    assert resp.status_code == 500
    assert str(tmp_path) not in resp.text
    assert "disk full" not in resp.text
    assert conn.committed == 0


def test_upload_db_failure_rolls_back_and_cleans_stored_file(upload_client) -> None:
    client, conn, tmp_path = upload_client
    user = _auth_user_row()
    conn.side_effects = [user, psycopg.OperationalError("connection lost")]
    token = create_access_token(str(user["id"]))

    resp = client.post(
        "/api/v1/statements/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("statement.csv", b"a,b\n1,2\n", CSV_MIME)},
    )

    assert resp.status_code == 500
    assert "connection lost" not in resp.text
    assert conn.rolled_back == 1
    assert conn.committed == 0
    # Stored file must be removed when DB persistence fails.
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_upload_forbidden_error_returns_403(upload_client) -> None:
    client, conn, _tmp = upload_client
    user = _auth_user_row()
    conn.side_effects = [user]
    token = create_access_token(str(user["id"]))

    with patch.object(
        StatementService,
        "upload_statement",
        side_effect=ForbiddenOperationError("Uploads are disabled for this user."),
    ):
        resp = client.post(
            "/api/v1/statements/upload",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("statement.csv", b"a,b\n1,2\n", CSV_MIME)},
        )

    assert resp.status_code == 403
    assert resp.json()["detail"] == "Uploads are disabled for this user."


def test_upload_with_owned_account_associates_account_id(upload_client) -> None:
    client, conn, tmp_path = upload_client
    user = _auth_user_row()
    account_id = uuid4()
    account_row = {
        "id": account_id,
        "user_id": user["id"],
        "name": "HDFC Savings",
        "account_type": "bank",
        "balance": "1000.00",
        "currency": "INR",
        "created_at": datetime.now(UTC),
    }
    token = create_access_token(str(user["id"]))

    def _insert_row():
        last_query = conn.executed[-1]
        statement_id = last_query.params[0]
        assert last_query.params[2] == account_id
        return _statement_row(
            statement_id=statement_id,
            user_id=user["id"],
            account_id=account_id,
            file_name="hdfc.csv",
            file_type="CSV",
            file_path=f"{user['id']}/{statement_id}.csv",
        )

    conn.side_effects = [user, account_row, _insert_row]

    resp = client.post(
        "/api/v1/statements/upload",
        headers={"Authorization": f"Bearer {token}"},
        data={"account_id": str(account_id)},
        files={"file": ("hdfc.csv", b"date,amount\n2026-12-01,250.00\n", CSV_MIME)},
    )

    assert resp.status_code == 201
    body = resp.json()
    assert body["account_id"] == str(account_id)
    assert body["upload_status"] == "VALIDATED"
    assert len(list(tmp_path.rglob("*.csv"))) == 1
    assert conn.committed == 1


def test_upload_with_unowned_or_missing_account_returns_404_without_storing_file(
    upload_client,
) -> None:
    client, conn, tmp_path = upload_client
    user = _auth_user_row()
    conn.side_effects = [user, None]
    token = create_access_token(str(user["id"]))

    resp = client.post(
        "/api/v1/statements/upload",
        headers={"Authorization": f"Bearer {token}"},
        data={"account_id": str(uuid4())},
        files={"file": ("hdfc.csv", b"date,amount\n2026-12-01,250.00\n", CSV_MIME)},
    )

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Account not found."
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []
    assert conn.committed == 0


def test_list_statement_uploads_filters_and_paginates(upload_client) -> None:
    client, conn, _tmp = upload_client
    user = _auth_user_row()
    account_id = uuid4()
    statement_id = uuid4()
    row = _statement_row(
        statement_id=statement_id,
        user_id=user["id"],
        account_id=account_id,
        file_name="nov.csv",
        file_type="CSV",
        upload_status="VALIDATED",
    )
    conn.side_effects = [user, {"total": 1}, [row]]
    token = create_access_token(str(user["id"]))

    resp = client.get(
        f"/api/v1/statements?account_id={account_id}&upload_status=VALIDATED&page=1&page_size=10",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert body["page"] == 1
    assert body["page_size"] == 10
    assert len(body["items"]) == 1
    assert body["items"][0]["id"] == str(statement_id)
    assert body["items"][0]["account_id"] == str(account_id)
    assert "file_path" not in body["items"][0]

    list_query = conn.executed[-1]
    assert list_query.params == (user["id"], account_id, "VALIDATED", 10, 0)


def test_get_statement_upload_metadata_owned_and_missing(upload_client) -> None:
    client, conn, _tmp = upload_client
    user = _auth_user_row()
    statement_id = uuid4()
    row = _statement_row(
        statement_id=statement_id,
        user_id=user["id"],
        file_name="dec.pdf",
        file_type="PDF",
        upload_status="VALIDATED",
    )
    conn.side_effects = [user, row]
    token = create_access_token(str(user["id"]))

    resp = client.get(
        f"/api/v1/statements/{statement_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == str(statement_id)
    assert body["file_type"] == "PDF"
    assert "file_path" not in body

    conn.side_effects = [user, None]
    missing_resp = client.get(
        f"/api/v1/statements/{uuid4()}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert missing_resp.status_code == 404
    assert missing_resp.json()["detail"] == "Statement upload not found."


def test_update_statement_upload_status_lifecycle_and_invalid_transition(
    upload_client,
) -> None:
    client, conn, _tmp = upload_client
    user = _auth_user_row()
    statement_id = uuid4()
    existing_processing = _statement_row(
        statement_id=statement_id,
        user_id=user["id"],
        file_name="jan.xlsx",
        file_type="XLSX",
        upload_status="PROCESSING",
    )
    updated_completed = _statement_row(
        statement_id=statement_id,
        user_id=user["id"],
        file_name="jan.xlsx",
        file_type="XLSX",
        upload_status="COMPLETED",
        total_transactions=42,
    )
    conn.side_effects = [user, existing_processing, updated_completed]
    token = create_access_token(str(user["id"]))

    resp = client.patch(
        f"/api/v1/statements/{statement_id}/status",
        headers={"Authorization": f"Bearer {token}"},
        json={"upload_status": "COMPLETED", "total_transactions": 42},
    )
    assert resp.status_code == 200
    assert resp.json()["upload_status"] == "COMPLETED"
    assert resp.json()["total_transactions"] == 42
    assert conn.committed == 1

    # Disallowed transition from COMPLETED -> UPLOADED returns 400.
    conn.side_effects = [user, updated_completed]
    invalid_resp = client.patch(
        f"/api/v1/statements/{statement_id}/status",
        headers={"Authorization": f"Bearer {token}"},
        json={"upload_status": "UPLOADED"},
    )
    assert invalid_resp.status_code == 400
    assert "Cannot transition" in invalid_resp.json()["detail"]


def test_repository_sql_uses_statement_uploads_and_no_import_batch_id() -> None:
    repo_source = Path("LedgerMind/backend/app/modules/statements/repository.py")
    if not repo_source.exists():
        repo_source = Path("app/modules/statements/repository.py")
    text = repo_source.read_text(encoding="utf-8")
    assert "statement_uploads" in text
    assert "import_batch_id" not in text
    assert "statement_upload_id" in text
