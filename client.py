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