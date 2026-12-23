import socket
import time
from pathlib import Path


# Scope: only accepts HTTP/1.1


HOST: str = "127.0.0.1"
PORT: int = 8080
MAX_HEADER_BYTES: int = 16 * 1024
MAX_DRAINING_BYTES: int = 64 * 1024


class HTTPError(Exception):
    def __init__(self, status: int, reason: str):
        self.status = status
        self.reason = reason


def main() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((HOST, PORT))
        server.listen(5)
        while True:
            conn, address = server.accept()
            conn.settimeout(2.0)
            with conn:
                buffer = bytearray()
                try:
                    result = read_request(conn, buffer)
                    if result is None:
                        continue
                    header, leftover = result
                    buffer = bytearray(leftover)
                    
                    method, path, version, headers, query = parse_request(header)
                    
                    if path in ["/", "/hello"]:
                        if method not in ["GET", "HEAD"]:
                            try_response(conn, 405, "Method Not Allowed", Allow="GET, HEAD")
                            continue

                        if path == "/":
                            file_bytes= read_files("index.html")
                            try_response(conn, 200, "OK", "text/html; charset=utf-8", file_bytes, method)
                            continue
                        else:
                            try_response(conn, 200, "OK", "text/plain; charset=utf-8", "Hello, World!", method)
                            continue
                    else:
                        try_response(conn, 404, "Not Found")
                        continue

                except HTTPError as error:
                    try_response(conn, error.status, error.reason)
                except OSError as error:
                    print(f"Socket Error: {error}")


def read_request(conn, buffer: bytearray) -> tuple[bytes, bytes] | None:
    while True:
        if b"\r\n\r\n" in buffer:
            header, delimit, leftover = buffer.partition(b"\r\n\r\n")
            return bytes(header), bytes(leftover)

        remaining: int = MAX_HEADER_BYTES - len(buffer)
        if remaining <= 0:
            raise HTTPError(431, "Request Header Fields Too Large")

        try:
            data: bytes = conn.recv(min(4096, remaining))
        except TimeoutError:
            raise HTTPError(408, "Request Timeout")
        if not data:
            return None
        buffer.extend(data)


def read_files(file_name: str) -> bytes:
    script_dir: Path = Path(__file__).resolve().parent
    file_path: Path = script_dir / file_name
    try:
        with open(file_path, "rb") as f:
            file: bytes = f.read()
            return file
    except OSError:
        raise HTTPError(500, "Internal Server Error")


def parse_request(header: bytes) ->  tuple[str, str, str, dict[str, str], str]:
    request: list[str] = (header.decode("latin-1")).split("\r\n")
    for req in request:
        if "\r" in req or "\n" in req:
            raise HTTPError(400, "Bad Request")

    try:
        method, target, version = request[0].split(" ")
    except ValueError:
        raise HTTPError(400, "Bad Request")

    request_line_check(method, target, version)
    path, question, query = target.partition("?")   
    
    parsed: dict[str, str] = {}
    for i in request[1:]:
        if ":" not in i:
            raise HTTPError(400, "Bad Request")

        field = i.split(":", 1)
        if not field[0].isascii():
            raise HTTPError(400, "Bad Request")
        
        name, value = field[0].upper(), field[1].strip(" \t")

        if any(char.isspace() for char in name) or name == "":
            raise HTTPError(400, "Bad Request")
        if name in parsed:
            raise HTTPError(400, "Bad Request")
        if name == "HOST" and value == "":
            raise HTTPError(400, "Bad Request")

        parsed[name] = value

    if "HOST" not in parsed:
        raise HTTPError(400, "Bad Request")

    return method, path, version, parsed, query


def request_line_check(method: str, target: str, version: str) -> None:
    HTTP_METHODS: list[str] = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "CONNECT", "OPTIONS", "TRACE"]
    if method not in HTTP_METHODS:
        raise HTTPError(501, "Not Implemented")

    # Rejects "http://host/" for simplicity and learning purposes
    if not target.startswith("/"):
        raise HTTPError(400, "Bad Request")

    if version.startswith("HTTP/"):
        major, sep, minor = version[5:].partition(".")
        if len(major) == 1 and len(minor) == 1 and major.isdigit() and minor.isdigit() and major.isascii() and minor.isascii():
            # Rejects everything except 1.1 for simplicity and learning purposes
            if version[5:] != "1.1":
                raise HTTPError(505, "HTTP Version Not Supported")
        else:
            raise HTTPError(400, "Bad Request")
    else:
        raise HTTPError(400, "Bad Request")


def send_response(
    conn,
    status_code: int,
    status_reason: str,
    content_type: str = "text/plain; charset=utf-8",
    message: str | bytes = "",
    method: str = "",
    **extra_headers
) -> None:
    
    body: bytes = message if isinstance(message, bytes) else message.encode("utf-8")
    headers: list[str] = [
        f"HTTP/1.1 {status_code} {status_reason}",
        f"Content-Type: {content_type}",
        f"Content-Length: {len(body)}",
    ]
    if extra_headers:
        for key, value in extra_headers.items():
            headers.append(f"{key}: {value}")
    headers.append("Connection: close")
    raw_headers: str = "\r\n".join(headers) + "\r\n\r\n"
    response: bytes = raw_headers.encode("latin-1")
    conn.sendall(response) if method == "HEAD" else conn.sendall(response + body)



def lingering_close(conn) -> None:
    consumed: int = 0
    deadline = time.monotonic() + 60.0
    conn.shutdown(socket.SHUT_WR)
    conn.settimeout(2.0)

    while time.monotonic() < deadline and consumed < MAX_DRAINING_BYTES:
        data: bytes = conn.recv(4096)
        if not data:
            break
        consumed += len(data)


def try_response(
    conn,
    status_code: int,
    status_reason: str,
    content_type: str = "text/plain; charset=utf-8",
    message: str | bytes = "",
    method: str = "",
    **extra_headers
) -> None:

    try:
        send_response(conn, status_code, status_reason, content_type, message, method, **extra_headers)
        lingering_close(conn)
    except TimeoutError:
        pass
    except OSError as error:
        print(f"Socket Error: {error}")


if __name__ == "__main__":
    main()