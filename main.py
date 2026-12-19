import socket


HOST: str = "127.0.0.1"
PORT: int = 8080
MAX_HEADER_BYTES: int = 16 * 1024 # 16KB


class HTTPError(Exception):
    def __init__(self, status: int, reason: str):
        self.status = status
        self.reason = reason


def main() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server.bind((HOST, PORT))
            server.listen(5)
            conn, address = server.accept()
            with conn:
                buffer: bytearray = bytearray()
                try:
                    result = read_request(conn, buffer)
                    if result is None:
                        print("Failed to read request.")
                        return None
                    header, header_delimit, leftover = result
                    buffer: bytearray = bytearray(leftover)
                    method, target, version, headers = parse_request(header)
                    print(headers)
                    send_response(conn, 200, "OK")
                except HTTPError as error:
                    send_response(conn, error.status, error.reason  )
            
        except OSError as error:
            print(f"Socket error: {error}")


def read_request(conn, buffer: bytearray) -> tuple[bytes, bytes, bytes] | None:
    while True:
        if b"\r\n\r\n" in buffer:
            header, delimit, leftover = buffer.partition(b"\r\n\r\n")
            return bytes(header), bytes(header + delimit), bytes(leftover)

        remaining: int = MAX_HEADER_BYTES - len(buffer)
        if remaining <= 0:
            raise HTTPError(431, "Request Header Fields Too Large")

        data: bytes = conn.recv(min(4096, remaining))
        if not data:
            return None
        buffer.extend(data)


def parse_request(header: bytes) ->  tuple[str, str, str, dict[str, str]]:
    request: list[str] = (header.decode("latin-1")).split("\r\n")
    try:
        method, target, version = request[0].split(" ")
        if parse_request_line(method, target, version):
            if "?" in target:
                path, question, query = target.partition("?")
            else:
                path: str = target
            print(path)

    except ValueError:
        raise HTTPError(400, "Bad Request")
    
    parsed: dict[str, str] = {}
    for i in request[1:]:
        if ":" not in i:
            raise HTTPError(400, "Bad Request")

        field = i.split(":", 1)
        name, value = field[0].upper(), field[1].strip()

        if any(char.isspace() for char in name) or name == "":
            raise HTTPError(400, "Bad Request")
        
        dangerous_dupe: list[str] = ["HOST", "CONTENT-LENGTH"]
        if name in parsed and name in dangerous_dupe:
            raise HTTPError(400, "Bad Request")

        parsed.update({name: value})

    if not "HOST" in parsed:
        raise HTTPError(400, "Bad Request")

    return method, path, version, parsed


def parse_request_line(method: str, target: str, version: str) -> bool:
    HTTP_METHODS: list[str] = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "CONNECT", "OPTIONS", "TRACE"]
    if method not in HTTP_METHODS:
        raise HTTPError(501, "Not Implemented")

    if not target.startswith("/"):
        raise HTTPError(400, "Bad Request")

    if version.startswith("HTTP/"):
        major, sep, minor = version[5:].partition(".")
        if len(major) == 1 and len(minor) == 1 and major.isdigit() and minor.isdigit() and major.isascii() and minor.isascii():
            if version[5:] != "1.1":
                raise HTTPError(505, "HTTP Version Not Supported")
        else:
            raise HTTPError(400, "Bad Request")
    else:
        raise HTTPError(400, "Bad Request")

    return True


def send_response(conn, status_code: int, reason: str, message: str = "") -> None:
    body: bytes = message.encode("utf-8")
    response: str = (f"HTTP/1.1 {status_code} {reason}\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n")
    conn.sendall((response.encode("latin-1") + body))



if __name__ == "__main__":
    main()