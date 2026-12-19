"""Consistent JSON error envelope for every API error."""
from rest_framework.response import Response
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    """
    Wrap DRF's default handler so every error has the same shape::

        {"status_code": 404, "error": "Not found.", "details": {...}}

    ``details`` is only present for validation errors (400) where field level
    messages are useful to mobile / React clients.
    """
    response = exception_handler(exc, context)
    if response is None:
        return None  # unhandled -> Django returns a 500

    data = response.data
    if isinstance(data, dict) and set(data.keys()) == {"detail"}:
        payload = {"status_code": response.status_code, "error": str(data["detail"])}
    else:
        payload = {
            "status_code": response.status_code,
            "error": "Validation failed." if response.status_code == 400 else "Request failed.",
            "details": data,
        }
    keep = ("WWW-Authenticate", "Allow", "Retry-After")
    headers = {name: response[name] for name in keep if response.has_header(name)}
    return Response(payload, status=response.status_code, headers=headers)
