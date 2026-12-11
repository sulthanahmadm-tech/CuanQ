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

## Modul 0 & 1: Cold Start Onboarding, PII Gate & Profiling

1. Baca `memory/user_profile.json` dan `memory/playbook_library.json`.
2. Jika `"initialized": false`:
   - Jalankan pemindaian & redaksi PII deterministik atas `context_drop/`:
     ```powershell
     uv run python scripts/pii_sanitizer.py scan-dir
     ```
   - Jika ada file `.pdf` berstatus `NEEDS_AGENT_READ_THEN_SANITIZE`, baca dengan tool `read_file` lalu saring ringkasannya via `uv run python scripts/pii_sanitizer.py sanitize --stdin`.
   - Ekstrak `skills`, `interests`, `assets`, `unfair_advantages`, `languages`, dan `warm_network` hanya dari teks yang sudah disanitasi.
   - Ajukan maksimal **5 pertanyaan ringkas** hanya untuk field yang masih kosong:
     1. Skill utama / hobi monetisasi, *unfair advantage* unik, & kemampuan bahasa (`id`, `en`).
     2. Modal uang tunai siap pakai (`liquid_capital_idr`).
     3. Jam luang bersih per hari (`daily_available_hours`).
     4. Aset fisik/digital, peta jaringan hangat (`warm_network`), & kanal pembayaran (`payment_rails`).
     5. Target cuan + tenggat waktu + toleransi risiko (`low`/`medium`/`high`) + cakupan pasar (`local`/`global`/`hybrid`).
   - Simpan hasil terstruktur ke `memory/user_profile.json` dengan `"initialized": true` dan `"last_updated": "YYYY-MM-DD"`, lalu **wajib** jalankan gerbang audit PII:
     ```powershell
     uv run python scripts/pii_sanitizer.py verify-profile
     ```
     *(Harus mengembalikan exit code `0` / `"clean": true` sebelum lanjut ke Modul 2.)*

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

### Langkah 3.1 — Pengumpulan Sinyal (Hybrid Native `last30days` + Lokal Indonesia)
1. **Deteksi Otomatis `last30days.py` (Global maupun Workspace):**
   ```powershell
   uv run python scripts/signal_filter.py --locate-last30days
   ```
   Jika `"installed": true` (misal terdeteksi di `~/.gemini/config/skills/last30days/scripts/last30days.py`), ikuti prosedur skill `last30days` dan simpan output JSON mesin (`--emit=json`) ke `.tmp/last30days_signals.json`.
2. **Sinyal Lokal Indonesia & Auto-Fallback:** Lakukan *web search* terarah untuk menangkap:
   - Keluhan/permintaan aktif pasar Indonesia (mis. `"butuh jasa ..."`, `"cari vendor ..."`, tren UMKM/TikTok/Shopee/IG 7 hari terakhir).
   - Format sinyal lokal ke `.tmp/local_signals.json` sesuai skema (`uv run python scripts/signal_filter.py --sample-schema`).

### Langkah 3.2 — Skoring Deterministik & Merge Hybrid Portfolio 2+1
Jalankan `scripts/signal_filter.py` (mendukung multi-input `--input` untuk menggabungkan output asli `last30days` + sinyal lokal Indonesia secara bersamaan):

```powershell
uv run python scripts/signal_filter.py `
  --input .tmp/last30days_signals.json `
  --input .tmp/local_signals.json `
  --deadline-days 30 `
  --risk-tolerance medium `
  --market-scope hybrid
```
*(Jika `last30days` gagal/tidak mengembalikan hasil, cukup berikan `--input .tmp/local_signals.json`.)*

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
  1. Kunci proyek ke Single Source of Truth via `progress_tracker.py init` (lengkapi `--smoke-test-hours 48` & `--sales-cycle-days`):
     ```powershell
     uv run python scripts/progress_tracker.py init `
       --goal "Beli HP Baru" `
       --target-idr 13000000 `
       --deadline-days 30 `
       --reality-status STRETCH_COMPATIBLE `
       --disclaimer-date 2026-12-12 `
       --business-model "Jasa Landing Page UMKM Cepat" `
       --market-scope local `
       --unit-margin-idr 2200000 `
       --ramp-up-days 5 `
       --min-daily-outreach 10 `
       --sales-cycle-days 3 `
       --smoke-test-hours 48 `
       --smoke-test-goal "Minimal 3 balasan tertarik atau 1 komitmen DP sebelum bikin portofolio penuh"
     ```
  2. Terbitkan **Tactical Execution Kit**:
     - Ringkasan Unit Economics & Capacity Check (100% angka dari `stage2`).
     - **Mode Pre-Sell / Smoke-Test 24–48 Jam:** Skrip validasi singkat (*pre-order* / *pitch test*) untuk membuktikan orang mau bayar sebelum produksi penuh. Setelah tes selesai, kunci hasilnya via:
       ```powershell
       uv run python scripts/progress_tracker.py smoke-test `
         --status PASSED `
         --evidence "4 UMKM tertarik, 1 sudah transfer DP Rp1.250.000"
       ```
     - **Roadmap 30 Hari**: Fase Smoke-Test (48 jam) → Fase Ramp-up (Hari 1–N) → Fase Eksekusi & Closing.
     - **Warm-First Marketing & Outreach Kit**: *Irresistible Offer*, skrip pesan WA/IG DM/Cold Email, dan **Peta Akuisisi 3 Pelanggan Pertama** yang memanfaatkan `capabilities.warm_network` (`former_clients`, `alumni_communities`, `local_business_contacts`, `referral_partners`) dan `unfair_advantages` sebelum *cold outreach*.

---

## Modul 5: Daily Check-in, Adaptive Re-Plan, Pivot Loop & Playbook Library

### Langkah 5.1 — Pencatatan Progres Harian (Wajib via CLI)
Setiap kali pengguna melaporkan aktivitas hariannya, jalankan:

```powershell
uv run python scripts/progress_tracker.py log `
  --day 1 `
  --action "Kirim 12 pesan penawaran ke pemilik UMKM di jaringan hangat" `
  --outreach 12 `
  --replies 3 `
  --leads 1 `
  --closing 0 `
  --net-income 0 `
  --notes "1 prospek minta contoh portofolio besok"
```

Skrip otomatis memperbarui `memory/project_state.json`, menghitung **`adaptive_replan`** (`pace_status`, `recommended_daily_outreach_now`, dan `todays_top_mission`), mengecek `pivot_alert`, dan me-render ulang `memory/active_projects.md`. **Jangan pernah mengedit `active_projects.md` atau `playbook_library.md` secara manual.**

### Langkah 5.2 — Penanganan Pemicu Pivot Loop (`pivot_alert`) & Post-Mortem
Periksa field `pivot_alert` dan `adaptive_replan` pada output JSON `progress_tracker.py log`:
- Selalu tampilkan **`todays_top_mission`** dan **`recommended_daily_outreach_now`** sebagai panduan aksi paling berdampak untuk besok/hari ini.
- Jika `trigger_level` adalah `WARNING_3D` (3–4 hari berturut-turut) atau `CRITICAL_PIVOT_5D` (>= 5 hari berturut-turut):
  - **`VOLUME_BOTTLENECK`**: Tegur dengan suportif bahwa volume *outreach* masih di bawah target harian minimum (`min_daily_outreach`). Jangan ganti ide bisnis dulu — perbaiki rutinitas & skrip singkat agar volume tercapai besok.
  - **`OFFER_OR_AUDIENCE_BOTTLENECK`**: Volume sudah cukup tetapi `0 leads`. Bedah ulang target audiens, sudut pandang masalah (*hook*), dan nilai penawaran.
  - **`CLOSING_BOTTLENECK`**: Ada *leads* tetapi `0 closing` melewati ambang `--sales-cycle-days`. Audit keberatan harga, bukti sosial/portofolio, skema DP/garansi risiko, dan skrip *follow-up*.
- Jika pengguna sepakat berganti strategi/model bisnis di tengah tenggat waktu, jalankan perintah `pivot` (otomatis mengarsipkan proyek lama **dan** menyimpan Post-Mortem permanen ke `memory/playbook_library.json` & `.md`):
  ```powershell
  uv run python scripts/progress_tracker.py pivot `
    --reason "0 leads setelah 5 hari dengan 60 outreach di niche A" `
    --what-worked "Pesan singkat 3 kalimat dapat reply rate 20% dari kontak alumni" `
    --lessons "Audiens niche A terlalu sensitif harga; geser ke B2B" `
    --playbook-rule "Selalu uji penawaran via kontak alumni sebelum cold DM massal" `
    --new-business-model "Jasa Audit & Optimasi Katalog Shopee" `
    --unit-margin-idr 1500000 `
    --reality-status REALISTIC `
    --market-scope local `
    --ramp-up-days 2 `
    --min-daily-outreach 10 `
    --sales-cycle-days 3
  ```
- Jika proyek selesai atau target tercapai, tutup proyek melalui `complete` agar *Personal Conversion Benchmarks* dan aturan playbook tersimpan permanen:
  ```powershell
  uv run python scripts/progress_tracker.py complete `
    --summary "Target Rp13jt tercapai pada Hari 24" `
    --what-worked "Pre-sell 48 jam via jaringan alumni dan DP 50% di muka" `
    --what-failed "Cold DM Instagram tanpa portofolio mini menghasilkan 0 leads" `
    --playbook-rule "Mulai setiap proyek dengan 10 kontak warm network + bukti mini 1 halaman"
  ```
