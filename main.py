# Scope: only accepts HTTP/1.1 and rejects "http://host/" for simplicity and learning purposes

import socket
import time
import traceback

from constants import (
    HOST, PORT,
    MAX_HEADER_BYTES, MAX_DRAINING_BYTES, MAX_CONNECTIONS, MAX_REQUESTS_PER_CONN,
    HTTP_METHODS, HTTP_STATUS,
    IDLE_TIMEOUT, REQUEST_TIMEOUT
)

from response import Response, HTTPError, lingering_close, try_response
from request import read_request, read_files, parse_request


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
                    head_flag = token[0].split(b" ", 1)[0] == b"HEAD"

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


if __name__ == "__main__":
    main()
