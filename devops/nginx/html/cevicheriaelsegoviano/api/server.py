#!/usr/bin/env python3
"""Admin API Server for Cevichería El Segoviano"""
import json, os, base64, uuid, mimetypes
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

BASE_DIR = "/home/rony/docker/manager/nginx/html/cevicheriaelsegoviano"
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
ADMIN_PASS = "segoviano2026"  # Simple password for admin access

class AdminHandler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def _auth(self):
        auth = self.headers.get("Authorization", "")
        return auth == f"Bearer {ADMIN_PASS}"

    def _json(self, data, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode())

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        if path == "/api/config":
            if os.path.exists(CONFIG_FILE):
                with open(CONFIG_FILE) as f:
                    data = json.load(f)
                self._json(data)
            else:
                self._json({"error": "Config not found"}, 404)
        elif path == "/api/uploads":
            files = []
            if os.path.exists(UPLOAD_DIR):
                for f in sorted(os.listdir(UPLOAD_DIR)):
                    fpath = os.path.join(UPLOAD_DIR, f)
                    if os.path.isfile(fpath):
                        files.append({"name": f, "url": f"/uploads/{f}", "size": os.path.getsize(fpath)})
            self._json(files)
        elif path == "/api/health":
            self._json({"status": "ok", "service": "admin-api"})
        else:
            self._json({"error": "Not found"}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        if path == "/api/config":
            if not self._auth():
                self._json({"error": "Unauthorized"}, 401)
                return
            content_len = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_len)
            try:
                data = json.loads(body)
                with open(CONFIG_FILE, "w") as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                self._json({"success": True, "message": "Configuración guardada"})
            except Exception as e:
                self._json({"error": str(e)}, 400)

        elif path == "/api/upload":
            if not self._auth():
                self._json({"error": "Unauthorized"}, 401)
                return
            content_len = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_len)
            try:
                data = json.loads(body)
                img_data = base64.b64decode(data["image"])
                ext = data.get("ext", "jpg")
                filename = f"gallery_{uuid.uuid4().hex[:8]}.{ext}"
                os.makedirs(UPLOAD_DIR, exist_ok=True)
                fpath = os.path.join(UPLOAD_DIR, filename)
                with open(fpath, "wb") as f:
                    f.write(img_data)
                self._json({"success": True, "url": f"/uploads/{filename}"})
            except Exception as e:
                self._json({"error": str(e)}, 400)

        else:
            self._json({"error": "Not found"}, 404)

if __name__ == "__main__":
    port = 8765
    server = HTTPServer(("127.0.0.1", port), AdminHandler)
    print(f"✅ Admin API corriendo en http://127.0.0.1:{port}")
    print(f"   Config: {CONFIG_FILE}")
    print(f"   Uploads: {UPLOAD_DIR}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n❌ Servidor detenido")
        server.server_close()
