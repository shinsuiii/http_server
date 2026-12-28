import time
from pathlib import Path

from constants import MAX_HEADER_BYTES, HTTP_METHODS
from response import HTTPError, Response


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


def parse_request(header: bytes) -> tuple[str, str, str, dict[str, str], str]:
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
