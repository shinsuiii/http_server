import time
from constants import MAX_HEADER_BYTES, HTTP_METHODS
from response import HTTPError, Response


def read_request(conn, buffer: bytearray, deadline: float) -> tuple[bytes, bytes] | None:
    while True:
        if b"\r\n\r\n" in buffer:
            header, delimit, leftover = buffer.partition(b"\r\n\r\n")
            return bytes(header), bytes(leftover)

        remaining: int = MAX_HEADER_BYTES - len(buffer)
        if remaining <= 0:
            raise HTTPError(Response(431, connection="close", raised_error=True))
        timeout_remaining: float = deadline - time.monotonic()
        if timeout_remaining <= 0:
            raise TimeoutError("Idle connection.")
        else:
            conn.settimeout(timeout_remaining)

        try:
            data: bytes = conn.recv(min(4096, remaining))
            if not data:
                return None
        except TimeoutError:
            print("Idle connection.")
        buffer.extend(data)


def parse_request(header: bytes) -> tuple[str, str, str, dict[str, str], str]:
    request: list[str] = (header.decode("latin-1")).split("\r\n")
    for req in request:
        if "\r" in req or "\n" in req:
            raise HTTPError(Response(400, b"Missing \\r or \\n.", connection="close", raised_error=True))

    try:
        method, target, version = request[0].split(" ")
    except ValueError:
        raise HTTPError(Response(400, b"Request line not separated by whitespace.", connection="close", raised_error=True))

    request_line_check(method, target, version)
    path, question, query = target.partition("?")   
    
    parsed: dict[str, str] = {}
    for i in request[1:]:
        if ":" not in i:
            raise HTTPError(Response(400, b"Missing colon for the header name.", connection="close", raised_error=True))

        field = i.split(":", 1)
        if not field[0].isascii():
            raise HTTPError(Response(400, b"Non-ASCII character in header.", connection="close", raised_error=True))
        
        name, value = field[0].upper(), field[1].strip(" \t")

        if any(char.isspace() for char in name) or name == "":
            raise HTTPError(Response(400, b"Whitespace in header name.", connection="close", raised_error=True))
        if name in parsed:
            raise HTTPError(Response(400, b"Duplicate header.", connection="close", raised_error=True))
        if name == "HOST" and value == "":
            raise HTTPError(Response(400, b"HOST header has no value.", connection="close", raised_error=True))
        if name == "CONTENT-LENGTH" or name == "TRANSFER-ENCODING":
            raise HTTPError(Response(400, b"Requests must not have a body.", connection="close", raised_error=True))

        parsed[name] = value

    if "HOST" not in parsed:
        raise HTTPError(Response(400, b"Missing HOST header.", connection="close", raised_error=True))

    return method, path, parsed
    # Removed version and query from being returned because they are not used.


def request_line_check(method: str, target: str, version: str) -> None:
    if method not in HTTP_METHODS:
        raise HTTPError(Response(501, b"Server does not support the method.", connection="close", raised_error=True))

    if not target.startswith("/"):
        raise HTTPError(Response(400, b"Missing path; lacking '/'.", connection="close", raised_error=True))

    if version.startswith("HTTP/"):
        major, sep, minor = version[5:].partition(".")
        if len(major) == 1 and len(minor) == 1 and major.isdigit() and minor.isdigit() and major.isascii() and minor.isascii():
            if version[5:] != "1.1":
                raise HTTPError(Response(505, b"HTTP version not supported.", connection="close", raised_error=True))
        else:
            raise HTTPError(Response(400, b"Version does not pass the vibe check.", connection="close", raised_error=True))
    else:
        raise HTTPError(Response(400, b"Version does not start with 'HTTP/'.", connection="close", raised_error=True))