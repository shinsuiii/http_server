import socket
import time
from dataclasses import dataclass, field

from constants import HTTP_STATUS, MAX_DRAINING_BYTES


@dataclass
class Response:
    status: int
    body: bytes | None = None
    content_type: str = "text/plain; charset=utf-8"
    headers: dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        if self.status not in HTTP_STATUS:
            raise ValueError(f"Unsupported HTTP Status Code: {self.status}")
        
        if self.body is None:
            self.body = HTTP_STATUS[self.status].encode("utf-8")


class HTTPError(Exception):
    def __init__(self, response: Response):
        self.response = response


def send_response(conn, response: Response, head_flag: bool) -> None:
    status: int = response.status
    body: bytes = response.body

    headers: list[str] = [
        f"HTTP/1.1 {status} {HTTP_STATUS[status]}",
        f"Content-Type: {response.content_type}",
        f"Content-Length: {len(body)}",
    ]        
    if response.headers:
        for key, value in response.headers.items():
            headers.append(f"{key}: {value}")
    headers.append("Connection: close")
    
    raw_headers: str = "\r\n".join(headers) + "\r\n\r\n"
    encoded_headers: bytes = raw_headers.encode("latin-1")

    if head_flag:
        conn.sendall(encoded_headers)
    else:
        conn.sendall(encoded_headers + body)


def lingering_close(conn) -> None:
    deadline: float = time.monotonic() + 2.0
    consumed: int = 0
    conn.shutdown(socket.SHUT_WR)

    remaining: float = deadline - time.monotonic()
    while remaining > 0 and consumed < MAX_DRAINING_BYTES:
        conn.settimeout(min(2.0, remaining))
        data: bytes = conn.recv(4096)
        if not data:
            break
        consumed += len(data)


def try_response(conn, response: Response, head_flag: bool) -> None:
    try:
        send_response(conn, response, head_flag)
        lingering_close(conn)
    except TimeoutError:
        pass
    except OSError as error:
        print(f"Socket Error: {error}")
