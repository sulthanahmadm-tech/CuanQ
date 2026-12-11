# Integrasi `last30days-skill` untuk CuanQ (v1.3)

CuanQ secara otomatis mendukung skill **`mvanhorn/last30days-skill` (v4.x)** baik yang terpasang **secara global** (`~/.gemini/config/skills/last30days/`) maupun **secara lokal** di folder workspace ini.

## Verifikasi Instalasi Otomatis

Jalankan perintah berikut dari root workspace CuanQ untuk mendeteksi `last30days.py` secara otomatis:

```powershell
uv run python scripts/signal_filter.py --locate-last30days
```

Jika sudah terpasang secara global (seperti di `~/.gemini/config/skills/last30days/scripts/last30days.py`), **kamu tidak perlu meng-clone ulang** ke dalam repo CuanQ.

## Alur Integrasi Native dengan `signal_filter.py`

`scripts/signal_filter.py` v1.3 secara native dapat membaca output `--emit=json` milik `last30days v4.x` (baik format `Report` dengan `ranked_candidates`/`items_by_source` maupun `DiscoveryReport` dengan `topics`), sekaligus menggabungkannya dengan sinyal pasar lokal Indonesia dalam satu perintah:

```powershell
uv run python scripts/signal_filter.py `
  --input .tmp/last30days_signals.json `
  --input .tmp/local_signals.json `
  --deadline-days 30 `
  --risk-tolerance low `
  --market-scope hybrid
```

## Mode Auto-Fallback

Jika `last30days.py` belum dikonfigurasi, terkena *rate limit*, atau pengguna berfokus ke pasar Indonesia, **Wan** tetap dapat menjalankan `signal_filter.py` hanya dengan input JSON terstruktur dari *web search* lokal (`uv run python scripts/signal_filter.py --sample-schema`).
