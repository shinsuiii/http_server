# Scope: only accepts HTTP/1.1, rejects "http://host/", and requests must not have a body for simplicity and learning purposes.
import socket
import time
import traceback
import threading
from constants import HOST, PORT, MAX_CONNECTIONS, IDLE_TIMEOUT
from response import Response, HTTPError, send_response, response_router, lingering_close, try_response
from request import read_request, parse_request


max_connections = threading.BoundedSemaphore(MAX_CONNECTIONS)
stop_event = threading.Event()


def main() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((HOST, PORT))
        server.listen(5)
        print(f"Serving on {HOST}:{PORT}")

        while not stop_event.is_set():
            max_connections.acquire()
            try:
                conn, address = server.accept()
            except OSError as error:
                max_connections.release()
                continue

            try:
                thread = threading.Thread(target=handle_connection, args=(conn, address), daemon=True)
                thread.start()
            except Exception:
                print("main(): Exception error.")
                conn.close()
                max_connections.release()
                traceback.print_exc()
                time.sleep(1.0)


def handle_connection(conn, address) -> None:
    with conn:
        try:
            req_per_conn: int = 0
            buffer: bytearray = bytearray()

            while True:
                method: str | None = None
                deadline: float = time.monotonic() + IDLE_TIMEOUT

                result: tuple[bytes, bytes] | None = read_request(conn, buffer, deadline)
                if result is None:
                    return
                header, leftover = result
                conn.settimeout(2.0)
                req_per_conn += 1

                method, path, headers = parse_request(header)
                buffer = bytearray(leftover)
                success_response: Response = response_router(method, path, req_per_conn, headers.get("CONNECTION"))
                if "close" in success_response.connection:
                    try_response(conn, success_response)
                    return
                else:
                    send_response(conn, success_response)

        except HTTPError as error:
            error.response.method = method
            if method is None:
                if buffer.startswith(b"HEAD "):
                    error.response.method = "HEAD"
                else:
                    error.response.method = "GET"
            error.response.connection = "close"

            try_response(conn, error.response)
            print(f"\nHTTP Error: {error.response.status}")
        except TimeoutError as error:
            print(error)
        except OSError as error:
            print(f"Socket Error: {error}")
        except Exception:
            try:
                print("handle_connection(): Exception error.")
                traceback.print_exc()
                conn.sendall(b"HTTP/1.1 500 Internal Server Error\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                lingering_close(conn)
            except OSError:
                return
        finally:
            max_connections.release()


if __name__ == "__main__":
    main()