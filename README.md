# HTTP/1.1 Server from Scratch

A small HTTP/1.1 server written in Python using **only raw TCP sockets**. There are no web frameworks and no `http.server`. Every byte of the protocol (request framing, parsing, routing, response serialization, connection lifecycle) is implemented by hand. I built it to learn how HTTP actually works on top of TCP.

- **Language:** Python 3.10+ (developed on 3.14, Windows)
- **Dependencies:** none (standard library only)

## Features

- **Persistent connections (keep-alive)** with a configurable per-connection request limit and `Connection: close` handling (case-insensitive, token lists such as `keep-alive, close`).
- **Correct stream framing.** A per-connection buffer survives across requests, so partial `recv()` reads and **pipelined requests** in a single packet are handled correctly.
- **Strict request parser** with protocol-accurate error handling (see the table below).
- **Concurrency:** thread-per-connection, capped by a bounded semaphore.
- **Slow-client protection:** a per-request deadline (not a per-`recv()` timeout), so a client trickling one byte per second cannot hold a slot forever; header size limit of 16 KiB.
- **`HEAD` semantics:** the correct `Content-Length` with no body, including on error responses.
- **Graceful connection teardown** (`shutdown(SHUT_WR)` followed by a bounded drain) so a response is not lost to a TCP reset.
- **Careful resource ownership:** sockets and connection slots are released on every failure path, verified by fault injection.

## Quick Start

```bash
python main.py
```

```
Serving on 127.0.0.1:8080
```

Then, from another terminal:

```bash
curl -i http://127.0.0.1:8080/hello
```

```
HTTP/1.1 200 OK
Content-Type: text/plain; charset=utf-8
Content-Length: 20
Connection: keep-alive

Welcome to my World!
```

```bash
curl -i http://127.0.0.1:8080/           # serves index.html
curl -I http://127.0.0.1:8080/hello      # HEAD: headers and Content-Length, no body
curl -i http://127.0.0.1:8080/nope       # 404, connection stays open
curl -v http://127.0.0.1:8080/hello http://127.0.0.1:8080/hello   # look for "Re-using existing connection"
```

## Routes

| Path     | Response                                   |
|----------|--------------------------------------------|
| `/`      | `200`, serves `index.html` as `text/html`  |
| `/hello` | `200`, plain-text greeting                 |
| other    | `404 Not Found`                            |

Only `GET` and `HEAD` are supported. Query strings are split off the path and ignored.

## Error Handling

The key design rule is to separate errors that leave the byte stream in a known position (safe to keep the connection) from errors that do not (must close).

| Situation                                                                                           | Status | Connection |
|-----------------------------------------------------------------------------------------------------|--------|------------|
| Unknown path                                                                                        | 404    | stays open |
| Known method other than `GET`/`HEAD` (adds `Allow: GET, HEAD`)                                      | 405    | stays open |
| Malformed request line or headers, missing/empty `Host`, duplicate singleton header, target not starting with `/`, bare `\r`/`\n` | 400    | closed     |
| Request declares a body (`Content-Length` / `Transfer-Encoding`), out of scope here                 | 400    | closed     |
| Header block over 16 KiB                                                                            | 431    | closed     |
| Unrecognized method                                                                                 | 501    | closed     |
| HTTP version other than 1.1                                                                         | 505    | closed     |
| Unexpected server error (for example, `index.html` unreadable)                                      | 500    | closed     |

Duplicate headers are merged with `, ` (as the spec allows), except for headers that must be singletons (`Host`, `Content-Type`, `Authorization`, `Proxy-Authorization`, `Max-Forwards`), which are rejected.

## How It Works

```
main thread                          one thread per connection
-----------                          --------------------------
acquire connection slot              loop:
accept()                               read_request()   -> find \r\n\r\n in the buffer, keep leftover bytes
start handler thread                   parse_request()  -> validate, build header dict
  (on failure: close socket,           response_router()-> choose response + Connection policy
   release slot, back off)             send_response()  -> headers + body (no body for HEAD)
                                     on close: lingering_close(); release slot
```

A few decisions worth calling out:

- **TCP is a byte stream, not a message stream.** `recv()` may return half a request or three requests. The buffer is only advanced after a request has parsed, and any bytes after `\r\n\r\n` belong to the next request.
- **Deadlines, not timeouts.** Each request gets an absolute deadline. Re-arming a timeout on every `recv()` would let a client that sends one byte per second hold a connection open indefinitely.
- **Lingering close.** Calling `close()` on a socket that still has unread incoming data makes the OS send an `RST` instead of a `FIN`, and the client's TCP stack can then discard a response that was already delivered. The server instead sends its response, half-closes with `shutdown(SHUT_WR)`, drains whatever the client is still sending (capped at 2 seconds and 64 KiB), and only then closes.
- **Explicit ownership.** `accept()` failing and starting the handler thread failing need different cleanup, so they are in separate `try` blocks. After a successful thread start, the thread owns both the socket and the connection slot.
- **`HEAD` everywhere.** Even errors raised before a request is fully parsed know whether to omit the body, because the method is recovered from the raw buffer.

## Configuration

All limits live in `constants.py`:

| Constant                | Default | Meaning                                        |
|-------------------------|---------|------------------------------------------------|
| `HOST`, `PORT`          | `127.0.0.1`, `8080` | Listen address                     |
| `MAX_CONNECTIONS`       | `100`   | Concurrent connections (one thread each)       |
| `MAX_REQUESTS_PER_CONN` | `100`   | Requests served before `Connection: close`     |
| `MAX_HEADER_BYTES`      | `16384` | Header block limit, then `431`                 |
| `MAX_DRAINING_BYTES`    | `65536` | Cap on data drained during lingering close     |
| `IDLE_TIMEOUT`          | `5.0`   | Seconds to receive a full request header block |

## Project Layout

```
main.py             accept loop, per-connection lifecycle, top-level error handling
request.py          stream framing (read_request) and validation/parsing (parse_request)
response.py         Response model, serialization, routing, lingering close
constants.py        limits, timeouts, HTTP method and status tables
index.html          page served at /
client.py           hand-written raw-socket scripts for manual experiments
test_server.py      main test suite (33 tests)
```

## Testing

The tests use raw sockets only (no HTTP client libraries). Their client reads exactly one response off the stream by following `Content-Length`, the way a real client does, so framing bugs show up as hangs or desyncs.

```bash
python main.py                    # terminal 1
python test_server.py             # terminal 2: 33 tests
python test_server.py head idle   # run only tests whose name contains these words
```

The suite covers pipelining, byte-by-byte delivery, a request split inside the `\r\n\r\n` delimiter, idle and slow-trickle timeouts, the connection cap and request cap, `HEAD` semantics, duplicate/malformed headers, oversized headers, and slot leaks after abandoned connections.

The lingering-close tests were written after discovering that the main suite still passed with `lingering_close` removed. They make the client sleep before reading so that a reset has time to arrive, and they check whether the server's close was a FIN or an RST. Without the lingering close, both fail; with it, both pass.

Notes on running the tests:

- They read their limits from `constants.py`. The limit tests run fastest with small values (for example `MAX_CONNECTIONS = 2` and `MAX_REQUESTS_PER_CONN = 3`), because they open limit-sized numbers of sockets.
- A full run takes roughly 30 seconds, mostly from the idle-timeout and slow-client tests.

## Scope and Limitations

This is a learning project, not a production server.

- `GET` and `HEAD` only. Requests with bodies are rejected, so there is no `POST`, no `Content-Length` request parsing, and no chunked encoding.
- Static routes only. `index.html` is read from disk on every request.
- No TLS, no `Date` or `Server` headers, no compression, caching headers, or range requests.
- Thread-per-connection does not scale like an event loop, and an idle keep-alive connection holds one of the `MAX_CONNECTIONS` slots until it times out.
- No signal handling or graceful shutdown of in-flight connections.
