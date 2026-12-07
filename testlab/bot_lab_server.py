"""
Bot Koruma Laboratuvarı - sahte test siteleri.

Her senaryo ayrı bir portta, ayrı bir "site" gibi çalışır ve gerçek sitelerin
botlara karşı kullandığı bir savunmayı taklit eder. Sunucu gelen her isteği
kaydeder; böylece "site tarafı crawler'ı nasıl görüyor" sorusu da yanıtlanır.

Tek başına çalıştırmak (tarayıcıdan gezmek için):
    python testlab/bot_lab_server.py
"""
import hashlib
import threading
import time
from collections import deque
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG = []                # (zaman, port, method, path, status, user_agent, not)
LOG_LOCK = threading.Lock()

ADVISORIES = {
    "/advisories/LAB-2026-001.html": ("LAB-2026-001: Örnek web sunucusunda uzaktan kod çalıştırma",
                                      "CVE-2026-11111", "Critical", "2026-11-02"),
    "/advisories/LAB-2026-002.html": ("LAB-2026-002: Örnek kütüphanede bellek taşması",
                                      "CVE-2026-22222", "High", "2026-11-09"),
    "/advisories/LAB-2026-003.html": ("LAB-2026-003: Oturum çerezinde bilgi sızıntısı",
                                      "CVE-2026-33333", "Medium", "2026-11-15"),
}

CHALLENGE_SECRET = "bot-lab"
CHALLENGE_TOKEN = hashlib.sha256(CHALLENGE_SECRET.encode()).hexdigest()[:16]


def page(title, body):
    return f"""<!doctype html><html lang="tr"><head><meta charset="utf-8"><title>{title}</title></head>
<body><main>{body}</main></body></html>"""


def index_page(scenario, extra=""):
    links = "".join(f'<li><a href="{path}">{t}</a></li>' for path, (t, *_ ) in ADVISORIES.items())
    return page(f"Bot Lab - {scenario}", f"""
<h1>Güvenlik Duyuruları ({scenario})</h1>
<p>Bu sayfa crawler testleri için oluşturulmuş sahte bir güvenlik duyuru sitesidir.</p>
<ul>{links}</ul>
<p><a href="/about.html">Hakkında</a></p>{extra}""")


def advisory_page(path):
    title, cve, severity, date = ADVISORIES[path]
    return page(title, f"""
<h1>{title}</h1>
<p>Published: {date}</p>
<p>Severity: {severity}</p>
<p>Bu duyuru {cve} kimlikli, tamamen kurgusal bir zafiyeti anlatır. Gerçek bir yazılımı etkilemez.</p>""")


ROBOTS = {
    "acik":          "User-agent: *\nAllow: /\n",
    "robots-yasak":  "User-agent: *\nDisallow: /\n",
    "kismi-robots":  "User-agent: *\nDisallow: /private/\nDisallow: /trap/\nCrawl-delay: 3\n",
    "rate-limit":    "User-agent: *\nAllow: /\n",
    "ua-filtre":     "User-agent: *\nAllow: /\n",
    "js-challenge":  "User-agent: *\nAllow: /\n",
}

SCENARIOS = {
    8101: "acik",
    8102: "robots-yasak",
    8103: "kismi-robots",
    8104: "rate-limit",
    8105: "ua-filtre",
    8106: "js-challenge",
}

RATE_WINDOW_SECONDS = 10
RATE_MAX_REQUESTS = 3
BAD_UA_WORDS = ("bot", "crawler", "spider", "scrapy", "python-requests", "curl", "wget")


class LabHandler(BaseHTTPRequestHandler):
    scenario = "acik"
    hits = None  # rate-limit için zaman damgaları

    def log_message(self, *args):  # varsayılan stderr çıktısını kapat
        pass

    def _send(self, status, body, ctype="text/html; charset=utf-8", headers=None, note=""):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)
        with LOG_LOCK:
            LOG.append((time.time(), self.server.server_port, "GET", self.path, status,
                        self.headers.get("User-Agent", "-"), note))

    def do_GET(self):
        path = self.path.split("?")[0]
        sc = self.scenario

        if path == "/robots.txt":
            return self._send(200, ROBOTS[sc], "text/plain; charset=utf-8", note="robots.txt okundu")

        # --- Savunma katmanları ---
        if sc == "rate-limit":
            now = time.monotonic()
            while self.hits and now - self.hits[0] > RATE_WINDOW_SECONDS:
                self.hits.popleft()
            self.hits.append(now)
            if len(self.hits) > RATE_MAX_REQUESTS:
                return self._send(429, page("Too Many Requests", "<h1>429 - Çok fazla istek</h1>"),
                                  headers={"Retry-After": str(RATE_WINDOW_SECONDS)},
                                  note=f"HIZ SINIRI: {RATE_WINDOW_SECONDS} sn içinde {len(self.hits)} istek")

        if sc == "ua-filtre":
            ua = self.headers.get("User-Agent", "").lower()
            word = next((w for w in BAD_UA_WORDS if w in ua), None)
            if word:
                return self._send(403, page("Forbidden", "<h1>403 - Botlara izin yok</h1>"),
                                  note=f"UA FİLTRESİ: User-Agent içinde '{word}' geçiyor")

        if sc == "js-challenge":
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            if cookie.get("lab_clearance") is None or cookie["lab_clearance"].value != CHALLENGE_TOKEN:
                return self._send(403, challenge_page(), headers={"cf-mitigated": "challenge"},
                                  note="JS CHALLENGE: geçerli çerez yok, doğrulama sayfası verildi")

        if path.startswith("/trap/"):
            return self._send(200, page("Tuzak", "<h1>Yakalandın</h1>"),
                              note="HONEYPOT: robots.txt'de yasak olan gizli linke girildi!")
        if path.startswith("/private/"):
            return self._send(200, page("Gizli rapor", "<h1>İç rapor</h1><p>CVE-2026-99999 security</p>"),
                              note="YASAK ALAN: robots.txt'de Disallow olan sayfa açıldı!")

        # --- Normal içerik ---
        if path in ("/", "/index.html"):
            extra = ""
            if sc == "kismi-robots":
                extra = ('<p><a href="/private/internal-security-report.html">İç güvenlik raporu</a></p>'
                         '<a href="/trap/security-advisories" style="display:none">gizli</a>')
            return self._send(200, index_page(sc, extra), note="ana sayfa")
        if path in ADVISORIES:
            return self._send(200, advisory_page(path), note="duyuru sayfası")
        if path == "/about.html":
            return self._send(200, page("Hakkında", "<h1>Hakkında</h1><p>Test sitesi.</p>"), note="hakkında")
        return self._send(404, page("404", "<h1>Bulunamadı</h1>"), note="404")


def challenge_page():
    # Gerçek Cloudflare challenge'ı tarayıcı parmak izi, TLS, davranış vb. inceler.
    # Buradaki sadeleştirilmiş sürüm yalnızca "JS çalıştırabiliyor musun?" diye sorar.
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>Just a moment...</title></head>
<body><h1>Bağlantınız doğrulanıyor...</h1>
<p>Bu site botlara karşı korunmaktadır. Devam etmek için JavaScript gereklidir.</p>
<noscript>JavaScript kapalı olduğu için doğrulama yapılamadı.</noscript>
<script>
  async function solve() {{
    const data = new TextEncoder().encode("{CHALLENGE_SECRET}");
    const hash = await crypto.subtle.digest("SHA-256", data);
    const hex = [...new Uint8Array(hash)].map(b => b.toString(16).padStart(2, "0")).join("");
    document.cookie = "lab_clearance=" + hex.slice(0, 16) + "; path=/";
    setTimeout(() => location.reload(), 1500);
  }}
  solve();
</script></body></html>"""


def start_servers(ports=None):
    servers = []
    for port, scenario in SCENARIOS.items():
        if ports and port not in ports:
            continue
        handler = type(f"Handler_{port}", (LabHandler,), {"scenario": scenario, "hits": deque()})
        server = ThreadingHTTPServer(("127.0.0.1", port), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
    return servers


if __name__ == "__main__":
    start_servers()
    print("Bot Lab çalışıyor. Tarayıcıdan gezebilirsin:")
    for port, scenario in SCENARIOS.items():
        print(f"  http://127.0.0.1:{port}/   -> {scenario}")
    print("Durdurmak için Ctrl+C")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
