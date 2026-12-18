import socket


HOST: str = "127.0.0.1"
PORT: int = 8080
MAX_HEADER_BYTES: int = 16 * 1024 # 16KB


class HTTPError(Exception):
    def __init__(self, status: int, message: str):
        self.status = status
        self.message = message


def main() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server.bind((HOST, PORT))
            server.listen(5)
            conn, address = server.accept()
            with conn:
                buffer: bytearray = bytearray()
                result = read_request(conn, buffer)
                if result is None:
                    print("Failed to read request.")
                    return None
                header, leftover = result
                buffer: bytearray = bytearray(leftover)

                try:
                    method, target, version, headers = parse_request(header)
                except HTTPError as error:
                    print(send_response(conn, error.status, error.message))
            
        except OSError as error:
            print(f"Socket error: {error}")


def read_request(conn, buffer: bytearray) -> tuple[bytes, bytes] | None:
    while True:
        if b"\r\n\r\n" in buffer:
            header, delimit, leftover = buffer.partition(b"\r\n\r\n")
            return bytes(header + delimit), bytes(leftover)

        remaining: int = MAX_HEADER_BYTES - len(buffer)
        if remaining <= 0:
            return None

        data: bytes = conn.recv(min(4096, remaining))
        if not data:
            return None
        buffer.extend(data)


def parse_request(header: bytes) ->  tuple[str, str, str, dict[str, str]] | dict[str, str]:
    raw_request: list[str] = (header.decode("latin-1")).split("\r\n\r\n")
    request: list[str] = raw_request[0].split("\r\n")

    try:
        method, target, version = request[0].split(" ")
    except ValueError:
        raise HTTPError(400, "Bad Request")
    path: str = target.split("?")[0]

    if version.startswith("HTTP/"):
        major, sep, minor = version[5:].partition(".")
        if len(major) == 1 and len(minor) == 1 and major.isdigit() and minor.isdigit() and major.isascii() and minor.isascii():
            if version[5:] != "1.1":
                raise HTTPError(505, "HTTP Version Not Supported")
        else:
            raise HTTPError(400, "Bad Request")
    else:
        raise HTTPError(400, "Bad Request")
    
    parsed: dict[str, str] = {}
    for i in request[1:]:
        if not ":" in i:
            raise HTTPError(400, "Bad Request")

        field = i.split(":", 1)
        name, value = field[0].upper(), field[1].strip()

        if " " in name:
            raise HTTPError(400, "Bad Request")
        if name in parsed:
            raise HTTPError(400, "Bad Request")
        
        parsed.update({name: value})

    if not "HOST" in parsed:
        raise HTTPError(400, "Bad Request")
    
    return method, path, version, parsed

def server_response(conn, body: bytes) -> None:
    response: str = (f"HTTP/1.1 200 OK\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n")
    conn.sendall((response.encode("latin-1") + body))
    return None


def send_response(conn, status_code: str, message: str) -> dict[str, str]:
    body: bytes = message.encode("utf-8")
    response: str = (f"HTTP/1.1 {status_code} {message}\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n")
    conn.sendall((response.encode("latin-1") + body))
    return {status_code: message}



if __name__ == "__main__":
    main()