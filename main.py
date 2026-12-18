import socket


HOST: str = "127.0.0.1"
PORT: int = 8080
MAX_HEADER_BYTES: int = 16 * 1024 # 16KB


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
                buffer = bytearray(leftover)
                print(header)
                http_response(conn, b"Hello, world!")
            
        except OSError as error:
            print(f"Socket error: {error}")

def read_request(conn, buffer: bytearray) -> tuple[bytes, bytes] | None:
    while True:
        if b"\r\n\r\n" in buffer:
            print("Delimiter found.")
            head, delimit, leftover = buffer.partition(b"\r\n\r\n")
            return bytes(head + delimit), bytes(leftover)

        remaining: int = MAX_HEADER_BYTES - len(buffer)
        if remaining <= 0:
            print("Request too large.")
            return None

        data: bytes = conn.recv(min(4096, remaining))
        if not data:
            print("Incomplete request.")
            return None
        buffer.extend(data)

def http_response(conn, body: bytes) -> None:
    response: str = (f"HTTP/1.1 200 OK\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n")
    conn.sendall((response.encode("utf-8") + body))
    return None


if __name__ == "__main__":
    main()