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
            raise HTTPError(Response(431, connection="close"))
        timeout_remaining: float = deadline - time.monotonic()
        if timeout_remaining <= 0:
            raise TimeoutError("Idle connection.")
        else:
            conn.settimeout(timeout_remaining)

        try:
            data: bytes = conn.recv(min(4096, remaining))
        except TimeoutError:
            raise HTTPError(Response(408, connection="close"))
        if not data:
            return None
        buffer.extend(data)


def parse_request(header: bytes) -> tuple[str, str, str, dict[str, str], str]:
    request: list[str] = (header.decode("latin-1")).split("\r\n")
    for req in request:
        if "\r" in req or "\n" in req:
            raise HTTPError(Response(400, b"Missing \\r or \\n.", connection="close"))

    try:
        method, target, version = request[0].split(" ")
    except ValueError:
        raise HTTPError(Response(400, b"Request line not separated by whitespace.", connection="close"))

    request_line_check(method, target, version)
    path, question, query = target.partition("?")   
    
    parsed: dict[str, str] = {}
    for i in request[1:]:
        if ":" not in i:
            raise HTTPError(Response(400, b"Missing colon for the header name.", connection="close"))

        field = i.split(":", 1)
        if not field[0].isascii():
            raise HTTPError(Response(400, b"Non-ASCII character in header.", connection="close"))
        
        name, value = field[0].upper(), field[1].strip(" \t")

        if any(char.isspace() for char in name) or name == "":
            raise HTTPError(Response(400, b"Whitespace in header name.", connection="close"))
        if name in parsed:
            raise HTTPError(Response(400, b"Duplicate header.", connection="close"))
        if name == "HOST" and value == "":
            raise HTTPError(Response(400, b"HOST header has no value.", connection="close"))

        parsed[name] = value

    if "HOST" not in parsed:
        raise HTTPError(Response(400, b"Missing HOST header.", connection="close"))

    if method in ["POST", "PUT", "PATCH"]:
        request_body(parsed)

    return method, path, version, parsed, query


def request_line_check(method: str, target: str, version: str) -> None:
    if method not in HTTP_METHODS:
        raise HTTPError(Response(501, b"Server does not support the method.", connection="close"))

    if not target.startswith("/"):
        raise HTTPError(Response(400, b"Missing path; lacking '/'.", connection="close"))

    if version.startswith("HTTP/"):
        major, sep, minor = version[5:].partition(".")
        if len(major) == 1 and len(minor) == 1 and major.isdigit() and minor.isdigit() and major.isascii() and minor.isascii():
            if version[5:] != "1.1":
                raise HTTPError(Response(505, b"HTTP version not supported.", connection="close"))
        else:
            raise HTTPError(Response(400, b"Version does not pass the vibe check.", connection="close"))
    else:
        raise HTTPError(Response(400, b"Version does not start with 'HTTP/'.", connection="close"))


def request_body(headers: dict):
    if "CONTENT-LENGTH" in headers or "TRANSFER-ENCODING" in headers:
        if "CONTENT-LENGTH" in headers and "TRANSFER-ENCODING" in headers:
            raise HTTPError(Response(400, b"Content-Length and Transfer-Encoding cannot be headers at the same time.", connection="close"))
        else:
            if "CONTENT-LENGTH" in headers:
                try:
                    content_length: int = int(headers.get("CONTENT-LENGTH"))
                except TypeError:
                    print(f"Request body is not supported with that method.")
                    
            else: # this is for Transfer-Encoding logic

                return
    else:
        raise HTTPError(Response(411, b"Specify the length of your request body.", connection="close"))