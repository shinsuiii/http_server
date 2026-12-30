# Scope: only accepts HTTP/1.1 and rejects "http://host/" for simplicity and learning purposes
import socket
import time
import traceback
import threading
from constants import (
    HOST, PORT,
    MAX_HEADER_BYTES, MAX_DRAINING_BYTES, MAX_CONNECTIONS, MAX_REQUESTS_PER_CONN,
    HTTP_METHODS, HTTP_STATUS,
    IDLE_TIMEOUT, REQUEST_TIMEOUT
)
from response import Response, HTTPError, send_response, response_router, lingering_close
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
                print("\nNew connection created.")
                thread = threading.Thread(target=serve_client, args=(conn, address), daemon=True)
                thread.start()

            except OSError as error:
                max_connections.release()
                continue
            except Exception:
                conn.close()
                max_connections.release()


def handle_connection(conn, address) -> None:
    with conn:
        try:
            req_per_conn: int = 0
            buffer: bytearray = bytearray()

            while True:
                deadline: float = time.monotonic() + 5.0
                result = read_request(conn, buffer, deadline)
                if result is None:
                    return
                conn.settimeout(2.0)
                req_per_conn += 1

                header, leftover = result
                buffer = bytearray(leftover)

                http_method, path, version, headers, query = parse_request(header)
                success_response: Response = response_router(http_method, path, req_per_conn)
                send_response(conn, success_response)

                if req_per_conn > MAX_REQUESTS_PER_CONN:
                    print("Maximum requests per connection reached.\n")
                    break
                print(f"{address}: Request #{req_per_conn}")

        except (OSError, TimeoutError):
            pass


def serve_client(conn, address) -> None:
    try:
        handle_connection(conn, address)

    except HTTPError as error:
        print(error.response)
        send_response(conn, error.response)
    except OSError as error:
        print(f"Socket Error: {error}")
    except Exception:
        try:
            print("serve_client(): Exception error stupid!")
            traceback.print_exc()
            conn.sendall(b"HTTP/1.1 500 Internal Server Error\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            lingering_close(conn)
        except OSError:
            pass
    finally:
        max_connections.release()


if __name__ == "__main__":
    main()