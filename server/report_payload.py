"""Read small, structured submissions without saving request metadata."""

import json


async def read_json_submission(scope, receive, limit: int) -> tuple[int, object]:
    headers = dict(scope["headers"])
    if headers.get(b"content-type") != b"application/json":
        return 415, None
    if scope["query_string"] or any(key in headers for key in (b"cookie", b"authorization")):
        return 400, None
    length = headers.get(b"content-length", b"")
    if not length.isdigit() or len(length) > len(str(limit)) or not 0 < int(length) <= limit:
        return 413, None
    size = int(length)
    content = bytearray()
    while True:
        message = await receive()
        if message["type"] != "http.request":
            return 400, None
        content.extend(message.get("body", b""))
        if len(content) > size:
            return 413, None
        if not message.get("more_body"):
            break
    if len(content) != size:
        return 400, None
    try:
        return 200, json.loads(content)
    except (ValueError, RecursionError):
        return 400, None
