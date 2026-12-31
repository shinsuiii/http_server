"""
Raw-socket tests for the Step 6 HTTP/1.1 server.

Put this file next to constants.py, start the server, then run:
    python test_server.py            # run everything
    python test_server.py head idle  # run tests whose name contains any of these words

Only `socket`, `time`, `sys` are used. No HTTP libraries.
"""
import socket
import sys
import time

from constants import HOST, PORT, MAX_CONNECTIONS, MAX_REQUESTS_PER_CONN, IDLE_TIMEOUT


# --------------------------------------------------------------------------
# Tiny client: owns one socket and one receive buffer, like a real client.
# --------------------------------------------------------------------------
class ConnectionClosed(Exception):
    pass


class Client:
    def __init__(self, timeout: float = 3.0):
        self.sock = socket.create_connection((HOST, PORT), timeout=timeout)
        self.buf = b""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass

    def send(self, data: bytes) -> None:
        self.sock.sendall(data)

    def _fill(self) -> None:
        """One recv(); raises ConnectionClosed on EOF."""
        data = self.sock.recv(4096)
        if not data:
            raise ConnectionClosed("server closed the connection")
        self.buf += data

    def read_response(self, head: bool = False):
        """
        Read exactly ONE response off the stream.
        Returns (status:int, headers:dict[lowercase name -> value], body:bytes).
        If head=True, the response is to a HEAD request: Content-Length is
        read but no body bytes are consumed.
        """
        while b"\r\n\r\n" not in self.buf:
            self._fill()
        raw_head, _, self.buf = self.buf.partition(b"\r\n\r\n")
        lines = raw_head.decode("latin-1").split("\r\n")

        version, status, _reason = lines[0].split(" ", 2)
        assert version == "HTTP/1.1", f"bad status line: {lines[0]!r}"

        headers = {}
        for line in lines[1:]:
            name, _, value = line.partition(":")
            headers[name.strip().lower()] = value.strip()

        assert "content-length" in headers, (
            "no Content-Length: the client cannot know where the body ends "
            f"(headers: {headers})"
        )
        length = int(headers["content-length"])

        if head:
            return int(status), headers, b""

        while len(self.buf) < length:
            self._fill()
        body, self.buf = self.buf[:length], self.buf[length:]
        return int(status), headers, body

    def at_eof(self, wait: float = 2.0) -> bool:
        """
        True if the server closes the connection (FIN or RST) within `wait`
        seconds AND sent no further bytes. False if extra bytes arrive or
        the connection is still open.
        """
        if self.buf:
            return False
        self.sock.settimeout(wait)
        try:
            data = self.sock.recv(4096)
        except socket.timeout:
            return False
        except ConnectionResetError:
            return True
        if data:
            self.buf += data
            return False
        return True


def req(method="GET", path="/", host=True, extra="", version="HTTP/1.1") -> bytes:
    """Build a request. `extra` is raw header text, each line ending in \\r\\n."""
    out = f"{method} {path} {version}\r\n"
    if host:
        out += "Host: localhost\r\n"
    out += extra
    out += "\r\n"
    return out.encode("latin-1")


# --------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------
def _oversized(method: bytes) -> bytes:
    return method + b" / HTTP/1.1\r\nHost: x\r\nX-Junk: " + b"a" * 20000

def test_431_second_request_get_after_head():
    with Client(timeout=5) as c:
        c.send(req("HEAD", "/hello"))
        c.read_response(head=True)
        try:
            c.send(_oversized(b"GET"))
        except OSError:
            pass
        status, h, body = c.read_response()
        assert status == 431 and len(body) > 0, (status, body)

def test_431_second_request_head_after_get():
    with Client(timeout=5) as c:
        c.send(req("GET", "/hello"))
        c.read_response()
        try:
            c.send(_oversized(b"HEAD"))
        except OSError:
            pass
        status, h, _ = c.read_response(head=True)
        assert status == 431, status
        assert c.at_eof(), "body sent in response to HEAD"

def test_basic_get_hello():
    with Client() as c:
        c.send(req("GET", "/hello"))
        status, h, body = c.read_response()
        assert status == 200, status
        assert body == b"Welcome to my World!", body
        assert h["connection"].lower() == "keep-alive", h


def test_basic_get_root_is_html():
    with Client() as c:
        c.send(req("GET", "/"))
        status, h, body = c.read_response()
        assert status == 200, status
        assert h["content-type"].startswith("text/html"), h
        assert len(body) == int(h["content-length"])


def test_404_keeps_connection_alive():
    with Client() as c:
        c.send(req("GET", "/nope"))
        status, h, body = c.read_response()
        assert status == 404, status
        assert len(body) > 0
        assert h["connection"].lower() == "keep-alive", f"404 should be reusable: {h}"
        # Prove the stream is still in sync by reusing it.
        c.send(req("GET", "/hello"))
        status, _, body = c.read_response()
        assert status == 200 and body == b"Welcome to my World!", (status, body)


def test_405_keeps_connection_alive():
    with Client() as c:
        c.send(req("POST", "/hello"))
        status, h, _ = c.read_response()
        assert status == 405, status
        assert "get" in h.get("allow", "").lower(), f"missing Allow header: {h}"
        assert h["connection"].lower() == "keep-alive", h
        c.send(req("GET", "/hello"))
        status, _, _ = c.read_response()
        assert status == 200, status


def test_pipelining_two_requests_one_send():
    with Client() as c:
        c.send(req("GET", "/nope") + req("GET", "/hello", extra="Connection: close\r\n"))
        s1, _, _ = c.read_response()
        s2, h2, b2 = c.read_response()
        assert s1 == 404, s1
        assert s2 == 200 and b2 == b"Welcome to my World!", (s2, b2)
        assert h2["connection"].lower() == "close", h2
        assert c.at_eof(), "server should close after Connection: close"


def test_pipelining_three_requests_one_send():
    with Client() as c:
        c.send(req("GET", "/hello") * 2 + req("GET", "/nope"))
        statuses = [c.read_response()[0] for _ in range(3)]
        assert statuses == [200, 200, 404], statuses


def test_partial_reads_byte_by_byte():
    with Client(timeout=5) as c:
        for byte in req("GET", "/hello"):
            c.send(bytes([byte]))
            time.sleep(0.01)
        status, _, body = c.read_response()
        assert status == 200 and body == b"Welcome to my World!", (status, body)


def test_partial_reads_split_inside_delimiter():
    with Client() as c:
        raw = req("GET", "/hello")
        cut = len(raw) - 2  # between the two \r\n of the final \r\n\r\n
        c.send(raw[:cut])
        time.sleep(0.3)
        c.send(raw[cut:])
        status, _, _ = c.read_response()
        assert status == 200, status


def test_head_has_length_but_no_body():
    with Client() as c:
        c.send(req("GET", "/hello"))
        _, get_h, get_body = c.read_response()

        c.send(req("HEAD", "/hello"))
        status, head_h, _ = c.read_response(head=True)
        assert status == 200, status
        assert int(head_h["content-length"]) == len(get_body), (
            "HEAD must report the Content-Length that GET would return"
        )
        # If the server wrongly sent a body, it would corrupt this next response.
        c.send(req("GET", "/hello"))
        status, _, body = c.read_response()
        assert status == 200 and body == b"Welcome to my World!", (
            "stream out of sync after HEAD: server probably sent a body"
        )


def test_head_404_has_no_body():
    with Client() as c:
        c.send(req("HEAD", "/nope"))
        status, h, _ = c.read_response(head=True)
        assert status == 404, status
        c.send(req("GET", "/hello"))
        status, _, body = c.read_response()
        assert status == 200 and body == b"Welcome to my World!", (status, body)


def test_head_error_has_no_body():
    # Missing Host -> 400. The response to a HEAD request must still have no body.
    with Client() as c:
        c.send(b"HEAD /hello HTTP/1.1\r\n\r\n")
        status, h, _ = c.read_response(head=True)
        assert status == 400, status
        assert h["connection"].lower() == "close", h
        assert c.at_eof(), "extra bytes after a HEAD error response (a body was sent)"


def test_connection_close_is_case_insensitive():
    for value in ("close", "Close", "CLOSE"):
        with Client() as c:
            c.send(req("GET", "/hello", extra=f"Connection: {value}\r\n"))
            status, h, _ = c.read_response()
            assert status == 200, status
            assert h["connection"].lower() == "close", f"Connection: {value} ignored -> {h}"
            assert c.at_eof(), f"server did not close for Connection: {value}"


def test_connection_header_token_list():
    with Client() as c:
        c.send(req("GET", "/hello", extra="Connection: keep-alive, close\r\n"))
        _, h, _ = c.read_response()
        assert h["connection"].lower() == "close", (
            f"'close' token inside a list was missed: {h}"
        )


def test_max_requests_per_connection():
    with Client() as c:
        for i in range(1, MAX_REQUESTS_PER_CONN + 1):
            c.send(req("GET", "/hello"))
            status, h, _ = c.read_response()
            assert status == 200, (i, status)
            expected = "close" if i == MAX_REQUESTS_PER_CONN else "keep-alive"
            assert h["connection"].lower() == expected, (i, h)
        assert c.at_eof(), "server should close after the last allowed request"


def test_idle_timeout_closes_connection():
    with Client(timeout=IDLE_TIMEOUT + 5) as c:
        start = time.monotonic()
        closed = c.at_eof(wait=IDLE_TIMEOUT + 3)
        elapsed = time.monotonic() - start
        assert closed, f"server did not close an idle connection within {elapsed:.1f}s"
        assert IDLE_TIMEOUT - 1 <= elapsed <= IDLE_TIMEOUT + 2, (
            f"closed after {elapsed:.1f}s, expected about {IDLE_TIMEOUT}s"
        )


def test_idle_timeout_applies_between_requests():
    with Client(timeout=IDLE_TIMEOUT + 5) as c:
        c.send(req("GET", "/hello"))
        c.read_response()
        start = time.monotonic()
        assert c.at_eof(wait=IDLE_TIMEOUT + 3), "keep-alive connection never timed out"
        assert time.monotonic() - start >= IDLE_TIMEOUT - 1


def test_slowloris_trickle_hits_deadline():
    # One byte every second, never finishing the headers. Because the deadline is
    # per request (not per recv), the server must cut us off near IDLE_TIMEOUT.
    c = Client(timeout=2)
    try:
        start = time.monotonic()
        closed = False
        for byte in b"GET /hello HTTP/1.1\r\nHost: x\r\nX-A: " + b"a" * 100:
            try:
                c.send(bytes([byte]))
            except OSError:
                closed = True
                break
            time.sleep(1)
            if time.monotonic() - start > IDLE_TIMEOUT + 4:
                break
        if not closed:
            closed = c.at_eof(wait=1)
        elapsed = time.monotonic() - start
        assert closed, "server let a trickling client hold a slot indefinitely"
        assert elapsed <= IDLE_TIMEOUT + 4, f"took {elapsed:.1f}s to cut us off"
    finally:
        c.close()


def test_concurrency_limit_queues_extra_client():
    time.sleep(0.5)  # let slots from earlier tests free up
    holders = []
    extra = None
    try:
        for _ in range(MAX_CONNECTIONS):
            h = Client()
            h.send(req("GET", "/hello"))
            assert h.read_response()[0] == 200
            holders.append(h)  # keep-alive: each one now holds a slot

        extra = Client(timeout=1.0)  # TCP handshake succeeds (backlog) ...
        extra.send(req("GET", "/hello"))
        try:
            extra.read_response()
            raise AssertionError("extra client was served although all slots were busy")
        except socket.timeout:
            pass  # ... but nobody answers it. Expected.

        holders.pop().close()  # free a slot
        extra.sock.settimeout(3.0)
        status, _, body = extra.read_response()
        assert status == 200 and body == b"Welcome to my World!", (status, body)
    finally:
        for h in holders:
            h.close()
        if extra:
            extra.close()


def test_many_parallel_clients_all_served():
    time.sleep(0.5)
    n = MAX_CONNECTIONS * 3
    clients = []
    try:
        for _ in range(n):
            c = Client(timeout=10)
            c.send(req("GET", "/hello", extra="Connection: close\r\n"))
            clients.append(c)
        for c in clients:
            status, _, body = c.read_response()
            assert status == 200 and body == b"Welcome to my World!"
            c.close()  # releases the slot for the next waiting client
    finally:
        for c in clients:
            c.close()


# ---- malformed input: every one of these must get an error and a close -----
def _expect_error_and_close(raw: bytes, expected_status: int):
    with Client() as c:
        c.send(raw)
        status, h, _ = c.read_response()
        assert status == expected_status, f"expected {expected_status}, got {status}"
        assert h["connection"].lower() == "close", h
        assert c.at_eof(), "server should close after a fatal error"


def test_400_missing_host():
    _expect_error_and_close(req("GET", "/hello", host=False), 400)

def test_400_duplicate_host():
    # req() adds Host automatically, so send raw bytes here
    _expect_error_and_close(b"GET /hello HTTP/1.1\r\nHost: a\r\nHost: b\r\n\r\n", 400)

def test_duplicate_headers_are_merged():
    with Client() as c:
        c.send(req("GET", "/hello", extra="X-A: 1\r\nX-A: 2\r\n"))
        assert c.read_response()[0] == 200

def test_400_header_without_colon():
    _expect_error_and_close(req("GET", "/hello", extra="NotAHeader\r\n"), 400)


def test_400_whitespace_in_header_name():
    _expect_error_and_close(req("GET", "/hello", extra="Bad Name: x\r\n"), 400)


def test_400_target_without_slash():
    _expect_error_and_close(req("GET", "hello"), 400)


def test_400_bare_lf_in_request_line():
    _expect_error_and_close(b"GET /hello HTTP/1.1\nHost: x\r\n\r\n", 400)


def test_400_body_not_allowed():
    _expect_error_and_close(req("GET", "/hello", extra="Content-Length: 5\r\n"), 400)


def test_501_unknown_method():
    _expect_error_and_close(req("BREW", "/hello"), 501)


def test_505_wrong_version():
    _expect_error_and_close(req("GET", "/hello", version="HTTP/1.0"), 505)


def test_431_header_too_large():
    with Client(timeout=5) as c:
        try:
            c.send(b"GET / HTTP/1.1\r\nHost: x\r\nX-Junk: " + b"a" * 20000)  # never ends
        except OSError:
            pass  # server may already have answered and shut down; fine
        status, h, _ = c.read_response()
        assert status == 431, status
        assert h["connection"].lower() == "close", h


def test_client_disconnect_mid_request_does_not_leak_slot():
    # Open and abandon MAX_CONNECTIONS half-sent requests. If slots leaked,
    # the follow-up request below would hang.
    for _ in range(MAX_CONNECTIONS):
        c = Client()
        c.send(b"GET /hello HTTP/1.1\r\nHo")
        c.close()
    time.sleep(0.5)
    with Client() as c:
        c.send(req("GET", "/hello"))
        assert c.read_response()[0] == 200


# --------------------------------------------------------------------------
# Runner
# --------------------------------------------------------------------------
def main() -> int:
    filters = [a.lower() for a in sys.argv[1:]]
    tests = [(n, f) for n, f in globals().items()
            if n.startswith("test_") and callable(f)]
    tests.sort(key=lambda t: t[1].__code__.co_firstlineno)  # definition order
    if filters:
        tests = [(n, f) for n, f in tests if any(w in n for w in filters)]

    try:
        socket.create_connection((HOST, PORT), timeout=1).close()
    except OSError as e:
        print(f"Cannot reach server at {HOST}:{PORT}: {e}")
        return 2

    passed = failed = 0
    for name, fn in tests:
        start = time.monotonic()
        try:
            fn()
            print(f"PASS  {name}  ({time.monotonic() - start:.1f}s)")
            passed += 1
        except AssertionError as e:
            print(f"FAIL  {name}: {e}")
            failed += 1
        except Exception as e:
            print(f"ERROR {name}: {type(e).__name__}: {e}")
            failed += 1

    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())