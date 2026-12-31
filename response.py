import socket
import time
from pathlib import Path
from dataclasses import dataclass, field
from constants import HTTP_STATUS, MAX_DRAINING_BYTES, MAX_REQUESTS_PER_CONN


@dataclass
class Response:
    status: int
    body: bytes | None = None
    method: str = "GET"
    content_type: str = "text/plain; charset=utf-8"
    connection: str = "keep-alive"
    headers: dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        if self.status not in HTTP_STATUS:
            raise ValueError(f"Unsupported HTTP Status Code: {self.status}")
        
        if self.body is None:
            self.body = HTTP_STATUS[self.status].encode("utf-8")

class HTTPError(Exception):
    def __init__(self, response: Response):
        self.response = response


def send_response(conn, response: Response) -> None:
    method: str = response.method
    headers: list[str] = [
        f"HTTP/1.1 {response.status} {HTTP_STATUS[response.status]}",
        f"Content-Type: {response.content_type}",
        f"Content-Length: {len(response.body)}",
    ]

    if response.headers:
        for key, value in response.headers.items():
            headers.append(f"{key}: {value}")
    headers.append(f"Connection: {response.connection}")
    
    raw_headers: str = "\r\n".join(headers) + "\r\n\r\n"
    encoded_headers: bytes = raw_headers.encode("latin-1")

    if method == "HEAD":
        conn.sendall(encoded_headers)
    else:
        conn.sendall(encoded_headers + response.body)


def response_router(method: str, path: str, req_count: int, headers: dict) -> Response:
    connection_status: str = "keep-alive"
    client_req: str = headers.get("CONNECTION")
    if client_req is None:
        client_req = "keep-alive"
    else:
        client_req = client_req.lower()
        if "," in client_req:
            values: list[str] = client_req.split(",")
            for val in values:
                if val.replace(" ", "") == "close":
                    client_req = val
                    break

    if req_count >= MAX_REQUESTS_PER_CONN or client_req == "close":
        connection_status = "close"

    if method not in ["GET", "HEAD"]:
        return Response(405, b"Known but unsupported method", connection=connection_status, headers={"Allow": "GET, HEAD"})

    if path == "/":
        return Response(200, read_files("index.html"), method, "text/html; charset=utf-8", connection_status)
    if path == "/hello":
        return Response(200, b"Welcome to my World!", method, connection=connection_status)
    return Response(404, method=method, connection=connection_status)


def read_files(file_name: str) -> bytes:
    script_dir: Path = Path(__file__).resolve().parent
    file_path: Path = script_dir / file_name
    try:
        with open(file_path, "rb") as f:
            file: bytes = f.read()
            return file
    except OSError:
        raise HTTPError(Response(500, connection="close"))


def lingering_close(conn) -> None:
    deadline: float = time.monotonic() + 2.0
    consumed: int = 0
    try:
        conn.shutdown(socket.SHUT_WR)
    except OSError:
        return

    remaining: float = deadline - time.monotonic()
    while remaining > 0 and consumed < MAX_DRAINING_BYTES:
        conn.settimeout(min(2.0, remaining))
        try:
            data: bytes = conn.recv(4096)
            if not data:
                break
        except OSError:
            return
        consumed += len(data)
        remaining = deadline - time.monotonic()


def try_response(conn, response: Response) -> None:
    try:
        send_response(conn, response)
        lingering_close(conn)
    except TimeoutError:
        return
    except OSError as error:
        print(f"Socket Error: {error}")
