---
name: cuanq-core
description: >-
  SOP inti CuanQ (Persona Wan) untuk menjalankan alur kerja Modul 0–5 secara
  deterministik: Cold Start Onboarding, Two-Stage Reality-Check (finance_calc.py),
  Hybrid Trend Radar (last30days + fallback via signal_filter.py), Grounded Unit
  Economics, serta Daily Tracking & Smart Pivot Loop (progress_tracker.py).
---

# CuanQ Core Execution SOP (Modul 0 – Modul 5)

Gunakan SOP ini sebagai panduan operasional wajib untuk setiap fase kerja **Wan** di CuanQ.

> **Catatan Runtime Python (Windows):** Jika perintah `python` mengarah ke alias Microsoft Store, jalankan seluruh skrip menggunakan `uv run python scripts/...` (Python 3.13 terverifikasi).

---

## Modul 0 & 1: Cold Start Onboarding & Profiling

1. Baca `memory/user_profile.json`.
2. Jika `"initialized": false`:
   - Cek isi folder `context_drop/` (abaikan `README.md`). Ekstrak `skills`, `interests`, `assets`, `languages`, dan pengalaman kerja/pendidikan dari file yang ditemukan.
   - **PII Guard:** Buang semua informasi pribadi sensitif (NIK, alamat lengkap, nomor telepon, rekening bank, email pribadi) sebelum menulis ke JSON.
   - Ajukan maksimal **5 pertanyaan ringkas** hanya untuk field yang masih kosong:
     1. Skill utama / hobi monetisasi + kemampuan bahasa (`id`, `en`).
     2. Modal uang tunai siap pakai (`liquid_capital_idr`).
     3. Jam luang bersih per hari (`daily_available_hours`).
     4. Aset fisik/digital, jaringan hangat (`warm_network`), & kanal pembayaran (`payment_rails`).
     5. Target cuan + tenggat waktu + toleransi risiko (`low`/`medium`/`high`) + cakupan pasar (`local`/`global`/`hybrid`).
   - Simpan hasil terstruktur ke `memory/user_profile.json` dengan `"initialized": true` dan `"last_updated": "YYYY-MM-DD"`.

---

## Modul 2: Reverse-Goal & Stage 1 Reality-Check (Pre-Check)

Begitu pengguna menyampaikan target finansial dan tenggat waktu, **wajib jalankan Stage 1** sebelum riset peluang:

```powershell
python scripts/finance_calc.py stage1 `
  --target-idr 13000000 `
  --deadline-days 30 `
  --daily-hours 3 `
  --capital-idr 500000 `
  --market-scope hybrid `
  --skill-level intermediate `
  --risk-tolerance medium
```

### Tindakan Berdasarkan `status`:
- **`UNREALISTIC`**: Sampaikan hasil secara jujur & empatik. Tampilkan `implied_hourly_rate_idr`, `realistic_projection_idr`, dan `recommended_deadline_days`. Tawarkan opsi: (a) turunkan target sesuai proyeksi realistis, (b) perpanjang tenggat waktu, atau (c) tambah jam luang/modal. Jangan lanjut ke Modul 3 sampai target disepakati ulang.
- **`STRETCH_COMPATIBLE`**: Beri tahu bahwa target ini *agresif* secara matematis dan akan diverifikasi ulang secara ketat di **Stage 2** setelah model bisnis & harga riil ditemukan. Lanjut ke Modul 3.
- **`REALISTIC`**: Lanjut langsung ke Modul 3.

---

## Modul 3: Hybrid Early-Rising & Evergreen Trend Radar

### Langkah 3.1 — Pengumpulan Sinyal (Hybrid + Auto-Fallback)
1. **Cek `last30days` (Global/Remote):** Jika `.agent/skills/last30days/scripts/last30days.py` tersedia dan API key aktif, jalankan untuk keyword irisan skill pengguna dan simpan outputnya ke `.tmp/raw_signals.json`.
2. **Sinyal Lokal Indonesia & Auto-Fallback:** Lakukan *web search* terarah untuk menangkap:
   - Keluhan/permintaan aktif pasar Indonesia (mis. `"butuh jasa ..."`, `"cari vendor ..."`, tren UMKM/TikTok/Shopee/IG 7 hari terakhir).
   - Sinyal global/remote tambahan jika `last30days.py` belum terpasang, gagal, atau tidak memiliki API key.
   - Format seluruh sinyal ke dalam file JSON `.tmp/signals_input.json` (cek skema dengan `python scripts/signal_filter.py --sample-schema`).

### Langkah 3.2 — Skoring Deterministik & Portfolio 2+1
Jalankan `scripts/signal_filter.py`:

```powershell
python scripts/signal_filter.py `
  --input .tmp/signals_input.json `
  --deadline-days 30 `
  --risk-tolerance medium `
  --market-scope hybrid
```

### Langkah 3.3 — Aturan Penyajian Output Modul 3
- Gunakan array `recommended_portfolio` dari output skrip.
- **Aturan Wajib:** Meskipun tenggat `<= 30 hari`, **jangan sembunyikan `EARLY_RISING_3_7D`**. Sajikan kombinasi seimbang:
  - **2 Opsi `EVERGREEN_DEMAND`** (Jalur Aman — dilengkapi bukti *Buying Intent* konkret).
  - **1 Opsi `EARLY_RISING_3_7D`** (Jalur Akselerator Viral — dilengkapi catatan kecepatan tren & tingkat risikonya).
- Tampilkan juga ringkasan berapa tren basi (`SATURATED_OR_LAGGING`) yang otomatis dibuang agar pengguna yakin tidak terjebak pasar jenuh.
- Minta pengguna memilih **1 opsi** untuk dibedah di Modul 4.

---

## Modul 4: Grounded Unit Economics (Stage 2) & Tactical Execution Kit

### Langkah 4.1 — Validasi Harga Kompetitor Riil
Lakukan *web search* harga pasar aktual untuk model yang dipilih (minimal 3 referensi kompetitor lokal/global) sebelum menentukan `--price-idr` dan estimasi `--cogs-idr`.

### Langkah 4.2 — Validasi Stage 2 (`finance_calc.py stage2`)
Jalankan simulasi penuh Unit Economics, *Capacity Ceiling*, *Cashflow/DP*, dan *Ramp-up Curve*:

```powershell
python scripts/finance_calc.py stage2 `
  --target-idr 13000000 `
  --deadline-days 30 `
  --daily-hours 3 `
  --capital-idr 500000 `
  --price-idr 2500000 `
  --cogs-idr 150000 `
  --platform-fee-pct 5 `
  --fixed-fee-idr 25000 `
  --fixed-setup-cost-idr 100000 `
  --fulfillment-hours-per-unit 8 `
  --outreach-hours-per-day 1 `
  --ramp-up-days 5 `
  --dp-pct 50 `
  --payout-delay-days 3
```

### Langkah 4.3 — Gerbang Keputusan Final
- **`UNREALISTIC`**: Jelaskan bottleneck spesifik dari output JSON (`blocking_issues`), tampilkan `realistic_projection_idr`, dan ajak pengguna mengutak-atik parameter (harga, DP, jam produksi, tenggat waktu, atau pindah ke opsi lain dari Modul 3) lalu jalankan `stage2` lagi.
- **`STRETCH_COMPATIBLE`**: Wajib tampilkan blok peringatan ini **sebelum** memulai proyek:
  > ⚠️ **DISCLAIMER RISIKO (`STRETCH_COMPATIBLE`)**
  > Target ini secara teknis kompatibel dengan keahlian/asetmu, namun masuk kategori agresif karena: [salin alasan spesifik dari `risk_warnings`]. CuanQ akan tetap membantumu mengeksekusi rencana terbaik, namun hasil akhir sangat bergantung pada disiplin *outreach* harian dan *closing rate* aktual di lapangan. Ketik setuju jika ingin mengunci target ini.
- **`REALISTIC`** (atau **`STRETCH_COMPATIBLE`** setelah user menyetujui disclaimer):
  1. Kunci proyek ke Single Source of Truth via `progress_tracker.py init`:
     ```powershell
     python scripts/progress_tracker.py init `
       --goal "Beli HP Baru" `
       --target-idr 13000000 `
       --deadline-days 30 `
       --reality-status STRETCH_COMPATIBLE `
       --disclaimer-date 2026-12-12 `
       --business-model "Jasa Landing Page UMKM Cepat" `
       --market-scope local `
       --unit-margin-idr 2200000 `
       --ramp-up-days 5 `
       --min-daily-outreach 10
     ```
  2. Terbitkan **Tactical Execution Kit**:
     - Ringkasan Unit Economics & Capacity Check (100% angka dari `stage2`).
     - **Validasi 48 Jam Pertama (*Smoke Test / Pre-Sell*)**: Langkah membuktikan minat bayar sebelum produksi penuh.
     - **Roadmap 30 Hari**: Fase Ramp-up (Hari 1–N) dan Fase Eksekusi & Closing.
     - **Marketing & Outreach Kit**: *Irresistible Offer*, skrip pesan WA/IG DM/Cold Email, dan rencana akuisisi 3 pelanggan pertama dari `warm_network` + *cold outreach* tanpa iklan berbayar.

---

## Modul 5: Daily Check-in, Progress Memory & Smart Pivot Loop

### Langkah 5.1 — Pencatatan Progres Harian (Wajib via CLI)
Setiap kali pengguna melaporkan aktivitas hariannya, jalankan:

```powershell
python scripts/progress_tracker.py log `
  --day 1 `
  --action "Kirim 12 pesan penawaran ke pemilik UMKM di jaringan hangat" `
  --outreach 12 `
  --replies 3 `
  --leads 1 `
  --closing 0 `
  --net-income 0 `
  --notes "1 prospek minta contoh portofolio besok"
```

Skrip otomatis memperbarui `memory/project_state.json` dan me-render ulang `memory/active_projects.md`. **Jangan pernah mengedit `active_projects.md` secara manual.**

### Langkah 5.2 — Penanganan Pemicu Pivot Loop (`pivot_alert`)
Periksa field `pivot_alert` pada output JSON `progress_tracker.py log`:
- Jika `trigger_level` adalah `WARNING_3D` (3–4 hari berturut-turut) atau `CRITICAL_PIVOT_5D` (>= 5 hari berturut-turut):
  - **`VOLUME_BOTTLENECK`**: Tegur dengan suportif bahwa volume *outreach* masih di bawah target harian minimum (`min_daily_outreach`). Jangan ganti ide bisnis dulu — perbaiki rutinitas & skrip singkat agar volume tercapai besok.
  - **`OFFER_OR_AUDIENCE_BOTTLENECK`**: Volume sudah cukup tetapi `0 leads`. Bedah ulang target audiens, sudut pandang masalah (*hook*), dan nilai penawaran.
  - **`CLOSING_BOTTLENECK`**: Ada *leads* tetapi `0 closing`. Audit keberatan harga, bukti sosial/portofolio, skema DP/garansi risiko, dan skrip *follow-up*.
- Jika pengguna sepakat berganti strategi/model bisnis di tengah tenggat waktu, jalankan perintah pivot agar histori proyek lama terarsip rapi dan sisa target tetap terhitung akurat:
  ```powershell
  python scripts/progress_tracker.py pivot `
    --reason "0 leads setelah 5 hari dengan 60 outreach di niche A" `
    --lessons "Audiens niche A terlalu sensitif harga; geser ke B2B" `
    --new-business-model "Jasa Audit & Optimasi Katalog Shopee" `
    --unit-margin-idr 1500000 `
    --reality-status REALISTIC `
    --market-scope local `
    --ramp-up-days 2 `
    --min-daily-outreach 10
  ```
