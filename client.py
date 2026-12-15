import socket
import time


# with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
#     client.connect(("127.0.0.1", 8080))
#     client.send(b"GET /a HTTP/1.1\r\nHost: x\r\n\r")
#     time.sleep(2)
#     client.send(b"\nGET /b HTTP/1.1\r\nHost")

with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
    client.connect(("127.0.0.1", 8080))
    client.send(b"GET / HTTP/1.1\r\nX: " + b"a" *20000)
