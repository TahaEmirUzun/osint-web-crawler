# Bot Koruma Laboratuvarı

Crawler'ın, sitelerin bot savunmalarına nasıl tepki verdiğini yerelde ve ücretsiz olarak gözlemlemek için hazırlanmış sahte test siteleri.

| Port | Senaryo | Taklit edilen savunma |
|------|---------|------------------------|
| 8101 | acik | Engel yok (kontrol grubu) |
| 8102 | robots-yasak | `robots.txt` içinde `Disallow: /` |
| 8103 | kismi-robots | `/private/` yasak, gizli honeypot link, `Crawl-delay: 3` |
| 8104 | rate-limit | 10 saniyede 3 istekten fazlasına HTTP 429 |
| 8105 | ua-filtre | User-Agent'ta "bot/crawler" geçerse HTTP 403 |
| 8106 | js-challenge | Cloudflare'in "Just a moment..." sayfasının basitleştirilmiş taklidi |

```bash
python testlab/run_lab.py             # crawler'ı tüm senaryolarda çalıştırır, iki taraftan rapor verir
python testlab/run_lab.py 8104        # tek senaryo
python testlab/bot_lab_server.py      # siteleri açık tutar, tarayıcıdan gezebilirsin
```

SSRF koruması yalnızca `127.0.0.1:8101-8106` için ve yalnızca bu betik içinde devre dışı bırakılır; crawler kodu değiştirilmez.
