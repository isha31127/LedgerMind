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
from fastapi.testclient import TestClient

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://test_user:test_pass@localhost:5432/ledgermind_test",
)
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-jwt-secret-key-at-least-32-bytes-long",
)

from app.core.exceptions import ForbiddenOperationError
from app.core.security import create_access_token
from app.db.connection import get_db_connection
from app.main import app
from app.modules.statements.router import get_statement_service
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
    file_path: str,
    upload_status: str = "VALIDATED",
) -> dict:
    return {
        "id": statement_id,
        "user_id": user_id,
        "account_id": None,
        "file_name": file_name,
        "file_type": file_type,
        "file_path": file_path,
        "upload_status": upload_status,
        "total_transactions": 0,
        "uploaded_at": datetime.now(UTC),
    }


@pytest.fixture()
def upload_client(tmp_path: Path):
    conn = FakeConnection()
    storage = LocalStatementStorage(base_dir=tmp_path)
    service = StatementService(storage=storage, max_file_size_bytes=1024)

    def _override_db():
        yield conn

    app.dependency_overrides[get_db_connection] = _override_db
    app.dependency_overrides[get_statement_service] = lambda: service
    try:
        with (
            patch("app.main.open_pool"),
            patch("app.main.close_pool"),
            TestClient(app) as client,
        ):
            yield client, conn, tmp_path
    finally:
        app.dependency_overrides.clear()


def test_statement_upload_route_registered_in_openapi() -> None:
    with (
        patch("app.main.open_pool"),
        patch("app.main.close_pool"),
        TestClient(app) as client,
    ):
        resp = client.get("/openapi.json")
    assert resp.status_code == 200
    paths = resp.json()["paths"]
    assert "/api/v1/statements/upload" in paths
    assert "post" in paths["/api/v1/statements/upload"]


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
