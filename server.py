from http.server import HTTPServer, SimpleHTTPRequestHandler
import urllib.request
import urllib.error
import json
from datetime import datetime, timedelta, timezone

class ProxyHandler(SimpleHTTPRequestHandler):
    def send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        # Kui küsitakse graafiku andmeid
        if self.path == '/api/graafik':
            # Arvutame vahemiku (tänane ja homne päev)
            now = datetime.now(timezone.utc)
            start = (now - timedelta(days=1)).strftime('%Y-%m-%dT00:00:00Z')
            end = (now + timedelta(days=2)).strftime('%Y-%m-%dT23:59:59Z')
            
            url = f'https://dashboard.elering.ee/api/nps/price?start={start}&end={end}'
            try:
                req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
                with urllib.request.urlopen(req, timeout=15) as response:
                    body = response.read()
                    content_type = response.headers.get_content_type()
                    if content_type != 'application/json':
                        raise ValueError("Eleringi vastus ei olnud JSON")

                payload = json.loads(body)
                if not isinstance(payload, dict) or not payload.get('success'):
                    raise ValueError("Eleringi vastus ei sisaldanud õnnestunud päringut")

                response_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(response_body)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(response_body)
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError, json.JSONDecodeError) as e:
                print(f"Viga Eleringist pärimisel: {e}")
                self.send_json(502, {
                    "success": False,
                    "error": "Elektrihindade teenus ei ole hetkel kättesaadav."
                })
        else:
            # Muul juhul näita tavalisi faile (index.html jne)
            super().do_GET()

print("Server töötab! Ava brauseris: http://localhost:8000")
HTTPServer(('localhost', 8000), ProxyHandler).serve_forever()