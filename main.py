# Scope: only accepts HTTP/1.1 and rejects "http://host/" for simplicity and learning purposes
import socket
import time
from pathlib import Path
from dataclasses import dataclass, field
import traceback


HOST: str = "127.0.0.1"
PORT: int = 8080

MAX_HEADER_BYTES: int = 16 * 1024
MAX_DRAINING_BYTES: int = 64 * 1024

HTTP_METHODS: list[str] = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "CONNECT", "OPTIONS", "TRACE"]
HTTP_STATUS: dict[int, str] = {
    # 1xx - Informational
    100: "Continue",
    101: "Switching Protocols",
    102: "Processing",
    103: "Early Hints",
    104: "Upload Resumption Supported",

    # 2xx - Successful
    200: "OK",
    201: "Created",
    202: "Accepted",
    203: "Non-Authoritative Information",
    204: "No Content",
    205: "Reset Content",
    206: "Partial Content",
    207: "Multi-Status",
    208: "Already Reported",
    226: "IM Used",

    # 3xx - Redirection
    300: "Multiple Choices",
    301: "Moved Permanently",
    302: "Found",
    303: "See Other",
    304: "Not Modified",
    305: "Use Proxy",
    306: "Unused",
    307: "Temporary Redirect",
    308: "Permanent Redirect",

    # 4xx - Client Errors
    400: "Bad Request",
    401: "Unauthorized",
    402: "Payment Required",
    403: "Forbidden",
    404: "Not Found",
    405: "Method Not Allowed",
    406: "Not Acceptable",
    407: "Proxy Authentication Required",
    408: "Request Timeout",
    409: "Conflict",
    410: "Gone",
    411: "Length Required",
    412: "Precondition Failed",
    413: "Content Too Large",
    414: "URI Too Long",
    415: "Unsupported Media Type",
    416: "Range Not Satisfiable",
    417: "Expectation Failed",
    418: "Unused",
    421: "Misdirected Request",
    422: "Unprocessable Content",
    423: "Locked",
    424: "Failed Dependency",
    425: "Too Early",
    426: "Upgrade Required",
    428: "Precondition Required",
    429: "Too Many Requests",
    431: "Request Header Fields Too Large",
    451: "Unavailable For Legal Reasons",

    # 5xx - Server Errors
    500: "Internal Server Error",
    501: "Not Implemented",
    502: "Bad Gateway",
    503: "Service Unavailable",
    504: "Gateway Timeout",
    505: "HTTP Version Not Supported",
    506: "Variant Also Negotiates",
    507: "Insufficient Storage",
    508: "Loop Detected",
    510: "Not Extended",
    511: "Network Authentication Required",
}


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


def main() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((HOST, PORT))
        server.listen(5)
        print(f"Serving on {HOST}:{PORT}")

        while True:
            try:
                conn, address = server.accept()
            except OSError as error:
                print(f"Socket Error: {error}")
                time.sleep(1.0)
                continue

            with conn:
                deadline: float = time.monotonic() + 5.0
                buffer: bytearray = bytearray()
                head_flag: bool = False
                try:
                    result = read_request(conn, buffer, deadline)
                    if result is None:
                        continue
                    conn.settimeout(2.0)
                    header, leftover = result
                    buffer = bytearray(leftover)
                    token: list[bytes] = header.split(b"\r\n", 1)
                    head_flag = token[0].split(b" ", 1)[0] ==  b"HEAD"

                    http_method, path, version, headers, query = parse_request(header)
                    if path in ["/", "/hello"]:
                        if http_method not in ["GET", "HEAD"]:
                            raise HTTPError(Response(405, headers={"Allow": "GET, HEAD"}))

                        if path == "/":
                            file_bytes: bytes = read_files("index.html")
                            try_response(conn, Response(200, file_bytes, "text/html; charset=utf-8"), head_flag)
                        else:
                            try_response(conn, Response(200, b"Welcome to my World!"), head_flag)
                    else:
                        raise HTTPError(Response(404))
                        
                except HTTPError as error:
                    print(error.response)
                    try_response(conn, error.response, head_flag)
                except OSError as error:
                    print(f"Socket Error: {error}")
                except Exception:
                    try:
                        traceback.print_exc()
                        conn.sendall(b"HTTP/1.1 500 Internal Server Error\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                        lingering_close(conn)
                    except OSError:
                        pass

def read_request(conn, buffer: bytearray, deadline: float) -> tuple[bytes, bytes] | None:
    while True:
        if b"\r\n\r\n" in buffer:
            header, delimit, leftover = buffer.partition(b"\r\n\r\n")
            return bytes(header), bytes(leftover)
        remaining: int = MAX_HEADER_BYTES - len(buffer)
        if remaining <= 0:
            raise HTTPError(Response(431))

        timeout_remaining: float = deadline - time.monotonic()
        if timeout_remaining <= 0:
            raise HTTPError(Response(408))
        else:
            conn.settimeout(timeout_remaining)

        try:
            data: bytes = conn.recv(min(4096, remaining))
        except TimeoutError:
            raise HTTPError(Response(408))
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
        raise HTTPError(Response(500))

def parse_request(header: bytes) ->  tuple[str, str, str, dict[str, str], str]:
    request: list[str] = (header.decode("latin-1")).split("\r\n")
    for req in request:
        if "\r" in req or "\n" in req:
            raise HTTPError(Response(400))

    try:
        method, target, version = request[0].split(" ")
    except ValueError:
        raise HTTPError(Response(400))

    request_line_check(method, target, version)
    path, question, query = target.partition("?")   
    
    parsed: dict[str, str] = {}
    for i in request[1:]:
        if ":" not in i:
            raise HTTPError(Response(400))

        field = i.split(":", 1)
        if not field[0].isascii():
            raise HTTPError(Response(400))
        
        name, value = field[0].upper(), field[1].strip(" \t")

        if any(char.isspace() for char in name) or name == "":
            raise HTTPError(Response(400))
        if name in parsed:
            raise HTTPError(Response(400))
        if name == "HOST" and value == "":
            raise HTTPError(Response(400))

        parsed[name] = value

    if "HOST" not in parsed:
        raise HTTPError(Response(400))

    return method, path, version, parsed, query

def request_line_check(method: str, target: str, version: str) -> None:
    if method not in HTTP_METHODS:
        raise HTTPError(Response(501))

    if not target.startswith("/"):
        raise HTTPError(Response(400))

    if version.startswith("HTTP/"):
        major, sep, minor = version[5:].partition(".")
        if len(major) == 1 and len(minor) == 1 and major.isdigit() and minor.isdigit() and major.isascii() and minor.isascii():
            if version[5:] != "1.1":
                raise HTTPError(Response(505))
        else:
            raise HTTPError(Response(400))
    else:
        raise HTTPError(Response(400))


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


if __name__ == "__main__":
    main()