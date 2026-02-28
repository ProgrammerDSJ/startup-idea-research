import http.server
import socketserver
import os

PORT = 3000
os.chdir(os.path.dirname(os.path.abspath(__file__)))


class NoCacheHandler(http.server.SimpleHTTPRequestHandler):
    """SimpleHTTPRequestHandler with Cache-Control: no-store on every response."""

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def log_message(self, format, *args):
        # Suppress per-request noise; keep server startup message only
        pass


with socketserver.TCPServer(("", PORT), NoCacheHandler) as httpd:
    print(f"Frontend running at http://localhost:{PORT}")
    httpd.serve_forever()
