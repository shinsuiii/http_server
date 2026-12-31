import time
from constants import MAX_HEADER_BYTES, HTTP_METHODS
from response import HTTPError, Response


def read_request(conn, buffer: bytearray, deadline: float) -> tuple[bytes, bytes] | None:
    while True:
        if buffer:
            method: str = buffer.decode("latin-1").split(" ")[0]

        if b"\r\n\r\n" in buffer:
            header, delimit, leftover = buffer.partition(b"\r\n\r\n")
            return bytes(header), bytes(leftover)

        remaining: int = MAX_HEADER_BYTES - len(buffer)
        if remaining <= 0:
            raise HTTPError(Response(431, method=method))
        timeout_remaining: float = deadline - time.monotonic()
        if timeout_remaining <= 0:
            raise TimeoutError("Idle connection.")
        else:
            conn.settimeout(timeout_remaining)

        try:
            data: bytes = conn.recv(min(4096, remaining))
            if not data:
                return None
            buffer.extend(data)
        except TimeoutError:
            print("Idle connection.")


def parse_request(header: bytes) -> tuple[str, str, dict[str, str]]:
    request: list[str] = (header.decode("latin-1")).split("\r\n")
    for req in request:
        if "\r" in req or "\n" in req:
            raise HTTPError(Response(400, b"Missing \\r or \\n."))

    try:
        method, target, version = request[0].split(" ")
    except ValueError:
        raise HTTPError(Response(400, b"Request line not separated by whitespace."))

    request_line_check(method, target, version)
    path, question, query = target.partition("?")   
    
    parsed: dict[str, str] = {}
    for i in request[1:]:
        if ":" not in i:
            raise HTTPError(Response(400, b"Missing colon for the header name."))

        field = i.split(":", 1)
        if not field[0].isascii():
            raise HTTPError(Response(400, b"Non-ASCII character in header."))
        
        name, value = field[0].upper(), field[1].strip(" \t")

        if any(char.isspace() for char in name) or name == "":
            raise HTTPError(Response(400, b"Whitespace in header name."))
        if name == "HOST" and value == "":
            raise HTTPError(Response(400, b"HOST header has no value."))
        if name == "CONTENT-LENGTH" or name == "TRANSFER-ENCODING":
            raise HTTPError(Response(400, b"Requests must not have a body."))
        if name in parsed:
            if name not in ["HOST", "CONTENT-TYPE", "AUTHORIZATION", "PROXY-AUTHORIZATION", "MAX-FORWARDS"]:
                parsed[name] = f"{parsed[name]}, {value}"
            else:
                raise HTTPError(Response(400, b"Duplicate header."))
        else:
            parsed[name] = value

    if "HOST" not in parsed:
        raise HTTPError(Response(400, b"Missing HOST header."))

    return method, path, parsed


def request_line_check(method: str, target: str, version: str) -> None:
    if method not in HTTP_METHODS:
        raise HTTPError(Response(501, b"Server does not support the method."))

    if not target.startswith("/"):
        raise HTTPError(Response(400, b"Missing path; lacking '/'."))

    if version.startswith("HTTP/"):
        major, sep, minor = version[5:].partition(".")
        if len(major) == 1 and len(minor) == 1 and major.isdigit() and minor.isdigit() and major.isascii() and minor.isascii():
            if version[5:] != "1.1":
                raise HTTPError(Response(505, b"HTTP version not supported."))
        else:
            raise HTTPError(Response(400, b"Version does not pass the vibe check."))
    else:
        raise HTTPError(Response(400, b"Version does not start with 'HTTP/'."))