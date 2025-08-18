import http.server
import socketserver
from pathlib import Path


def serve_directory(directory: str, port: int = 8000) -> None:
    basedir = Path(directory).resolve()
    handler = http.server.SimpleHTTPRequestHandler

    class RootedHandler(handler):
        # Python 3.7+ supports 'directory' parameter
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(basedir), **kwargs)

    with socketserver.TCPServer(("127.0.0.1", port), RootedHandler) as httpd:
        print(f"Serving {basedir} at http://127.0.0.1:{port} (Ctrl+C to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")

