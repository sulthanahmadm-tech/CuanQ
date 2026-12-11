# Integrasi `last30days-skill` untuk CuanQ

Folder ini disiapkan sebagai tempat instalasi skill eksternal **`mvanhorn/last30days-skill`** untuk mendukung riset sinyal pasar global/remote di **Modul 3 (Hybrid Trend Radar)**.

## Cara Instalasi (Opsional namun Direkomendasikan untuk Pasar Global/Remote)

1. Clone repositori sumber ke direktori ini:
   ```powershell
   git clone https://github.com/mvanhorn/last30days-skill.git .agent/skills/last30days-tmp
   Copy-Item -Recurse -Force .agent/skills/last30days-tmp/* .agent/skills/last30days/
   Remove-Item -Recurse -Force .agent/skills/last30days-tmp
   ```
2. Konfigurasikan environment variable / API key yang dibutuhkan oleh `last30days.py` pada file `.env` di root workspace (jangan pernah commit `.env` ke Git).
3. Verifikasi keberadaan skrip utama di `.agent/skills/last30days/scripts/last30days.py`.

## Mode Auto-Fallback (Tanpa API Key / Pasar Lokal Indonesia)

Jika `last30days.py` belum terpasang, terkena *rate limit*, atau pengguna berfokus ke pasar Indonesia, **CuanQ tidak akan berhenti bekerja**:
- **Wan** secara otomatis mengaktifkan mode `web_search_fallback` dengan mengumpulkan sinyal pasar lokal/global via *web search* terstruktur.
- Data hasil riset diformat sesuai skema JSON yang dapat dilihat melalui perintah:
  ```powershell
  python scripts/signal_filter.py --sample-schema
  ```
- Seluruh sinyal tetap diproses secara deterministik oleh `scripts/signal_filter.py` untuk menerapkan filter anti-lagging dan aturan tampilan **Portfolio 2+1** (`2 EVERGREEN_DEMAND + 1 EARLY_RISING_3_7D`).
