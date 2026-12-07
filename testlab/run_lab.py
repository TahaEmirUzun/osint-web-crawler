"""
Bot Koruma Laboratuvarı - crawler'ı sahte sitelere karşı çalıştırır ve
hem crawler'ın hem de sitenin gözünden ne olduğunu raporlar.

Çalıştırma (repo kök dizininden):
    python testlab/run_lab.py            # tüm senaryolar
    python testlab/run_lab.py 8103 8104  # sadece seçilen portlar

Not: Crawler'ın SSRF koruması localhost'u engeller. Bu betik, korumayı SADECE
laboratuvar portları (127.0.0.1:8101-8106) için devre dışı bırakır; crawler
kodunun kendisi değiştirilmez.
"""
import logging
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from urllib.parse import urlparse  # noqa: E402

import bot_lab_server as lab  # noqa: E402
from app.services import crawler  # noqa: E402

_original_check = crawler.get_url_rejection_reason


def lab_only_check(url, resolve=True):
    parsed = urlparse(url)
    if parsed.hostname == "127.0.0.1" and parsed.port in lab.SCENARIOS:
        return None
    return _original_check(url, resolve=resolve)


crawler.get_url_rejection_reason = lab_only_check

EXPECTATIONS = {
    "acik": "Engel yok: 3 duyuru toplanmalı.",
    "robots-yasak": "robots.txt 'Disallow: /' diyor: crawler hiç sayfa açmamalı.",
    "kismi-robots": "/private/ ve gizli /trap/ linki atlanmalı, istekler arası 3 sn beklenmeli.",
    "rate-limit": "10 sn'de 3 istekten fazlasına 429 dönüyor: engellenen sayfalar atlanmalı, art arda 3 engelde tarama durmalı.",
    "ua-filtre": "User-Agent'ta 'crawler' geçiyor: 403 ile reddedilmeli.",
    "js-challenge": "JS çalıştıramayan istemci doğrulama sayfasında (403) kalmalı.",
}


def run(port):
    scenario = lab.SCENARIOS[port]
    url = f"http://127.0.0.1:{port}/"
    print("\n" + "=" * 72)
    print(f"SENARYO: {scenario}  ({url})")
    print(f"Beklenen: {EXPECTATIONS[scenario]}")
    print("-" * 72)

    start_log = len(lab.LOG)
    started = time.time()
    engine = crawler.CrawlerEngine(delay=1, max_pages=10, max_depth=2)
    outcome = ""
    try:
        result = engine.crawl(url)
        outcome = (f"Tamamlandı: {result.pages_visited} sayfa, {len(result.records)} kayıt, "
                   f"{result.errors} hata" + (", ENGEL NEDENİYLE DURDU" if result.blocked else ""))
        for rec in result.records:
            print(f"  + {rec['title']} | {rec['cve']} | {rec['severity']}")
        for msg in result.error_messages:
            print(f"  ! {msg}")
    except crawler.CrawlerError as exc:
        outcome = f"{exc.__class__.__name__}: {exc}"
    elapsed = time.time() - started
    time.sleep(0.2)  # sunucu thread'inin son isteği kaydetmesini bekle

    print(f"CRAWLER SONUCU: {outcome}  ({elapsed:.1f} sn)")
    print("SİTENİN GÖRDÜĞÜ İSTEKLER:")
    for ts, p, method, path, status, ua, note in lab.LOG[start_log:]:
        if p != port:
            continue
        print(f"  +{ts - started:5.1f}s  {status}  {path:<40} {note}")
    if scenario == "ua-filtre":
        print(f"  (Gelen User-Agent: {engine.user_agent})")


def main():
    logging.basicConfig(level=logging.WARNING, format="    [crawler log] %(message)s")
    ports = [int(a) for a in sys.argv[1:]] or list(lab.SCENARIOS)
    lab.start_servers(ports)
    time.sleep(0.3)
    for port in ports:
        run(port)
    print("\n" + "=" * 72)
    print("Bitti. Tarayıcıda denemek için: python testlab/bot_lab_server.py")


if __name__ == "__main__":
    main()
