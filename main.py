# Scope: only accepts HTTP/1.1, rejects "http://host/", and requests must not have a body for simplicity and learning purposes.
import socket
import time
import traceback
import threading
from constants import HOST, PORT, MAX_CONNECTIONS, IDLE_TIMEOUT
from response import Response, HTTPError, send_response, response_router, lingering_close, try_response
from request import read_request, parse_request


max_connections = threading.BoundedSemaphore(MAX_CONNECTIONS)


def main() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((HOST, PORT))
        server.listen(5)
        print(f"Serving on {HOST}:{PORT}")

        while True:
            max_connections.acquire()
            try:
                conn, address = server.accept()
                print("New connection created.")
                thread = threading.Thread(target=handle_connection, args=(conn, address), daemon=True)
                thread.start()
            except OSError as error:
                max_connections.release()
            except Exception:
                max_connections.release()


def handle_connection(conn, address) -> None:
    with conn:
        try:
            req_per_conn: int = 0
            buffer: bytearray = bytearray()

            while True:
                deadline: float = time.monotonic() + IDLE_TIMEOUT
                result = read_request(conn, buffer, deadline)
                if result is None:
                    return
                header, leftover = result
                buffer = bytearray(leftover)

                conn.settimeout(2.0)
                req_per_conn += 1
                http_method, path, headers = parse_request(header)

                success_response: Response = response_router(http_method, path, req_per_conn, headers)
                if success_response.connection == "close":
                    print("Connection closed.")
                    try_response(conn, success_response)
                    return
                else:
                    send_response(conn, success_response)

                print(f"{address}: Request #{req_per_conn}")

        except HTTPError as error:
            print(f"HTTP Error: {error.response}")
            try:
                try_response(conn, error.response)
            except OSError:
                pass
        except TimeoutError as error:
            print(error)
        except OSError as error:
            print(f"Socket Error: {error}")
        except Exception:
            try:
                print("handle_connection(): Exception error stupid!")
                traceback.print_exc()
                conn.sendall(b"HTTP/1.1 500 Internal Server Error\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                lingering_close(conn)
            except OSError:
                pass
        finally:
            max_connections.release()


if __name__ == "__main__":
    main()