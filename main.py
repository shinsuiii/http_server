import socket


HOST: str = "127.0.0.1"
PORT: int = 8080
MAX_HEADER_BYTES: int = 16 * 1024 # 16KB


def main():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server.bind((HOST, PORT))
            server.listen(5)
            conn, address = server.accept()
            with conn:
                result = read_request(conn)
                if result is None:
                    print("Failed to read request.")
                    return
                
                header, leftover = result
                print(header)
            
        except OSError as error:
            print(f"Socket error: {error}")

def read_request(conn):
    buffer: bytearray = bytearray()
    while True:
        remaining: int = MAX_HEADER_BYTES - len(buffer)
        data: bytes = conn.recv(min(4096, remaining))
        if not data:
            print("Incomplete request.")
            return None

        if remaining <= 0:
            print("Request too large.")
            return None

        buffer.extend(data)
        if b"\r\n\r\n" in buffer:
            print("Delimiter found.")
            head, delimit, leftover = buffer.partition(b"\r\n\r\n")
            return bytes(head + delimit), bytes(leftover)


if __name__ == "__main__":
    main()