"""A stand-in web proxy that refuses every request and writes down what was asked (Trackway's offline runs).

Trackway runs DIPLO on a saved data snapshot with the network off (docs/TRACKWAY.md, "Saved data"). Pointing
HTTPS_PROXY and HTTP_PROXY at this proxy switches the network off the same way the release checks do
(tests.yml points them at a closed port), with one difference: every attempt is logged, one JSON line per
request ({"t", "host", "method", "target"}), so Trackway can tell which star asked for data the snapshot did not
have and fail it loudly instead of letting the archive look-up come out "not measured".

    python scripts/offline_proxy.py --port 18080 --log offline-requests.jsonl &
    HTTPS_PROXY=http://127.0.0.1:18080 HTTP_PROXY=http://127.0.0.1:18080 NO_PROXY= python ...

Nothing is ever forwarded: the answer is always "403 Trackway runs offline".
"""
import argparse, json, socketserver, threading, time
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

_lock = threading.Lock()


def host_of(method, target, headers=None):
    """The host a request was for: CONNECT host:port (HTTPS) or an absolute URL (plain HTTP through a proxy)."""
    if method == 'CONNECT':
        return target.rsplit(':', 1)[0].strip('[]').lower()
    h = urlsplit(target).hostname
    if not h and headers is not None:
        h = (headers.get('Host') or '').rsplit(':', 1)[0]
    return (h or '').lower()


def make_handler(log_path):
    class Refuse(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.0'

        def _refuse(self):
            row = dict(t=round(time.time(), 3), host=host_of(self.command, self.path, self.headers),
                       method=self.command, target=self.path[:300])
            with _lock, open(log_path, 'a') as fh:
                fh.write(json.dumps(row) + '\n')
            body = b'Trackway runs offline: this request was refused and logged (docs/TRACKWAY.md)\n'
            self.send_response(403, 'Trackway runs offline')
            self.send_header('Content-Type', 'text/plain')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Connection', 'close')
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)

        do_CONNECT = do_GET = do_POST = do_HEAD = do_PUT = do_DELETE = do_OPTIONS = do_PATCH = _refuse

        def log_message(self, *a):      # the JSON log is the record; keep the job log quiet
            pass

    return Refuse


class Server(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def read_log(path, start=0):
    """(rows, new offset): the requests logged after byte `start` of the log (none if there is no log)."""
    try:
        with open(path, 'rb') as fh:
            fh.seek(start)
            data = fh.read()
    except OSError:
        return [], start
    rows = []
    for line in data.decode('utf-8', 'replace').splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    return rows, start + len(data)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--port', type=int, default=18080)
    ap.add_argument('--log', required=True)
    a = ap.parse_args(argv)
    open(a.log, 'a').close()
    with Server(('127.0.0.1', a.port), make_handler(a.log)) as srv:
        srv.serve_forever()


if __name__ == '__main__':
    main()
