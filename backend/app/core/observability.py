
from app.core.logging_config import request_id_var


def get_request_id() -> str:
    """
    Retrieve the current request correlation ID.

    Can be used by routers, services and repositories.
    """

    return request_id_var.get()
