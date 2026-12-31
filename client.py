import socket
import time


def fail_half_baked_request():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.send(b"GET /a HTTP/1.1\r\nHost: x\r\n\r")
        time.sleep(2)
        client.send(b"\nGET /b HTTP/1.1\r\nHost")

def fail_incomplete():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.send(b"GET / HTTP/1.1\r\n")

def fail_too_large():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.send(b"GET / HTTP/1.1\r\nX: " + b"a" * 20000)
        time.sleep(1)

def double_req():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.send(b"GET /a HTTP/1.1\r\nHost: x\r\n\r\nGET /b HTTP/1.1\r\nHost: x\r\n\r\n")
        input("press Enter to close")

def request():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.sendall(b"GET /hello?name=x HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nUser-Agent: curl/8.23.0\r\nAccept: */*\r\n\r\n")

def GET_content_length():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.sendall(b"GET /hello HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nUser-Agent: curl/8.23.0\r\nContent-Length: 0\r\nAccept: */*\r\n\r\n")

def request_POST():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.sendall(b"POST /hello HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nUser-Agent: curl/8.23.0\r\nContent-Length: 22\r\nAccept: */*\r\n\r\nThis is a POST request")

def request_HEAD():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.sendall(b"HEAD / HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nUser-Agent: curl/8.23.0\r\nAccept: */*\r\n\r\n")

def request_duplicate():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.sendall(b"GET /hello?name=x HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nUser-Agent: curl/8.23.0\r\nContent-Length: 13\r\nAccept: */*\r\nAccept: */*\r\n\r\n")

def request_bad():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.sendall(b"GET /hello?name=x HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nUser-Agent : curl/8.23.0\r\nContent-Length: 13\r\nAccept: */*\r\n\r\n")

def request_no_host():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.sendall(b"GET /hello?name=x HTTP/1.1\r\nUser-Agent: curl/8.23.0\r\nContent-Length: 13\r\nAccept: */*\r\n\r\n")

def request_not_supported_http():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.sendall(b"GET /hello?name=x HTTP/2.0\r\nHost: 127.0.0.1:8080\r\nUser-Agent: curl/8.23.0\r\nContent-Length: 13\r\nAccept: */*\r\n\r\n")

def request_no_query():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.sendall(b"GET /hello HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nUser-Agent: curl/8.23.0\r\nContent-Length: 13\r\nAccept: */*\r\n\r\n")

def request_extra_space():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.sendall(b"GET /hello HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nUser-Agent: \ncurl/8.23.0\r\nContent-Length: 13\r\nAccept: */*\r\n\r\n")

def request_http_path():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.sendall(b"GET http://host/users?name=x HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nUser-Agent: curl/8.23.0\r\nContent-Length: 13\r\nAccept: */*\r\n\r\n")

def request_http_path():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.connect(("127.0.0.1", 8080))
        client.sendall(b"GET /hello?name=x HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nUser-Agent: curl/8.23.0\r\nAccept: */*\r\n\r\n")

def dead_server():
    s = socket.create_connection(("127.0.0.1", 8080))
    time.sleep(3)

def request_no_head():
    s = socket.create_connection(("127.0.0.1", 8080))
    s.sendall(b"HEAD / HTTP/1.1\r\n\r\n")
    print(s.recv(4096))

def byte_trickle():
    s = socket.create_connection(("127.0.0.1", 8080))
    t = time.monotonic()
    try:
        for ch in b"GET / HTTP/1.1\r\nHost: x\r\n":
            s.send(bytes([ch])); time.sleep(1)
        print(s.recv(4096))
    finally:
        print(f"elapsed: {time.monotonic() - t:.1f}s")