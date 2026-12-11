# Product Requirements Document (PRD): CuanQ v1.3

| Atribut | Detail |
| :--- | :--- |
| **Nama Produk** | CuanQ |
| **Persona Agent** | **Wan** (Personal Business & Execution Assistant) |
| **Versi Dokumen** | 1.3 (Local-First Antigravity Edition — 100% Critic-Clean) |
| **Status** | Ready for Execution |
| **Target Pengguna** | Individu yang membutuhkan akselerasi pendapatan (*side hustle* / *micro-business* / *remote freelancing*) berbasis keahlian, aset yang dimiliki, dan sinyal pasar aktual (Hybrid: Lokal Indonesia + Global Remote). |

---

## 1. Ringkasan Eksekutif & Proposisi Nilai

**CuanQ** adalah asisten eksekusi bisnis lokal berbasis AI yang mengubah target finansial spesifik dan tenggat waktu menjadi rencana aksi bisnis yang terukur, realistis, dan berbasis data pasar nyata.

Berbeda dengan *chatbot* generik yang hanya memberi daftar ide klise, CuanQ beroperasi dengan pendekatan **Neuro-Symbolic (Brain + Tools)**:
1. **Context-Aware & Privacy-Safe:** Mengunci profil kapabilitas, modal, aset, jaringan hangat (*warm network*), kanal pembayaran, dan waktu luang melalui *Cold Start Onboarding* atau auto-scan folder `context_drop/` dengan redaksi data sensitif (PII).
2. **Two-Stage Reality-Checked:** Menguji kelayakan matematis dalam 2 tahap via `scripts/finance_calc.py` — **Stage 1 (Pre-Check)** sebelum riset untuk menyaring target mustahil, dan **Stage 2 (Post-Model Validation)** setelah harga pasar aktual ketemu untuk menguji Unit Economics, *Capacity Ceiling*, *Cashflow/DP*, dan *Ramp-up Curve*.
3. **Hybrid Anti-Lagging Trend Radar:** Menggabungkan `mvanhorn/last30days-skill` (sinyal global/remote) dengan *web search* terstruktur (pasar Indonesia & auto-fallback) melalui `scripts/signal_filter.py`. Menggunakan prioritas adaptif berbasis tenggat waktu, toleransi risiko, dan *Buying Intent*, dengan aturan **Portfolio Output (2 `EVERGREEN_DEMAND` + 1 `EARLY_RISING_3_7D`)** agar radar viral tetap hidup tanpa mengorbankan jalur aman.
4. **100% Grounded Execution & Single Source of Truth:** Seluruh log harian, perhitungan pace, konversi funnel, riwayat pivot, dan deteksi *Pivot Loop* dikelola secara deterministik di `memory/project_state.json` melalui `scripts/progress_tracker.py` dan di-render otomatis ke `memory/active_projects.md`.

---

## 2. Arsitektur Sistem Lokal & Struktur Direktori

```text
CuanQ/
├── PRD.md                                  # Dokumen spesifikasi produk v1.1 ini
├── AGENTS.md                               # Konstitusi global: Persona Wan, Cold Start, Reality-Check, & Zero-Guessing
├── .gitignore                              # Melindungi file pribadi di context_drop/, .env, dan cache lokal
├── .agent/
│   └── skills/
│       ├── cuanq-core/
│       │   └── SKILL.md                    # SOP lengkap alur kerja Modul 0–5 & perintah CLI skrip lokal
│       └── last30days/
│           └── README.md                   # Panduan instalasi github.com/mvanhorn/last30days-skill & fallback
├── memory/
│   ├── user_profile.json                   # Memori persisten identitas, skill, unfair advantage, warm network, modal, & aset
│   ├── project_state.json                  # Single Source of Truth (SSoT) proyek aktif, smoke-test, log funnel, & arsip
│   ├── active_projects.md                  # Dashboard Markdown ramah manusia (auto-rendered oleh progress_tracker.py)
│   ├── playbook_library.json               # SSoT Post-Mortem lintas proyek & personal conversion benchmarks asli user
│   └── playbook_library.md                 # Pustaka pelajaran permanen (auto-rendered oleh progress_tracker.py)
├── context_drop/
│   └── README.md                           # Folder dropzone (CV, portofolio, catatan) + aturan privasi PII
└── scripts/
    ├── pii_sanitizer.py                    # Sanitasi PII deterministik context_drop/ & audit gate user_profile.json
    ├── finance_calc.py                     # Two-Stage Reality-Check: Pre-Check, Unit Economics, Capacity, Cashflow & Ramp-up
    ├── signal_filter.py                    # Native adapter last30days v4.x + Hybrid multi-input + Buying Intent + Portfolio 2+1
    └── progress_tracker.py                 # CLI init/smoke-test/log/pivot/complete/status/render & Adaptive Re-Plan
```

### Pembagian Peran Komponen (Brain vs. Tools)
* **LLM (Otak / Orchestrator — "Wan"):** Memahami konteks pengguna, melakukan *web search* harga kompetitor & sinyal lokal, menjahit irisan keahlian dengan peluang pasar, menulis *irresistible offer* & skrip *outreach*, serta menegakkan komunikasi persona Wan. **Dilarang menghitung manual** angka finansial, agregasi log harian, atau mengarang tren.
* **Python Scripts (Tangan / Deterministik):**
  * `finance_calc.py`: Validasi Stage 1 (*Implied Hourly Rate* & modal) dan Stage 2 (HPP, fee platform, margin bersih, *Capacity Ceiling*, *Working Capital/Cashflow*, *Ramp-up Curve*).
  * `signal_filter.py`: Skoring objektif `age_days`, `velocity_per_day`, `buying_intent_score`, `supply_gap_score`, dan pemilihan portofolio rekomendasi.
  * `progress_tracker.py`: Pencatatan progres harian ke `memory/project_state.json`, hitung ulang sisa target/pace/konversi, deteksi flag *Pivot Loop*, pengarsipan pivot, dan auto-render `memory/active_projects.md`.
* **Local Filesystem (Memori Persisten):** Menyimpan `user_profile.json`, `project_state.json`, dan `active_projects.md` agar seluruh konteks dan angka tetap akurat lintas sesi percakapan.

---

## 3. Spesifikasi Fungsional (Modul 0 – Modul 5)

### Modul 0: Cold Start Onboarding & Deterministic PII-Safe Ingestion
* Saat `memory/user_profile.json` bernilai `"initialized": false`, Wan wajib menjalankan `uv run python scripts/pii_sanitizer.py scan-dir` untuk memindai dan meredaksi PII sensitif (NIK, NPWP, nomor HP/WA, email pribadi, nomor rekening, dan alamat rumah lengkap) dari file di `context_drop/` (`.md`, `.txt`, `.csv`, `.json`, `.docx`). Untuk file `.pdf`, hasil bacaannya disaring via `pii_sanitizer.py sanitize --stdin`.
* Wan mengekstrak *skill*, pengalaman, bahasa, *unfair advantages*, dan aset hanya dari teks yang sudah disanitasi.
* Wan menampilkan **Sapaan Cold Start** berisi 5 poin ringkas untuk melengkapi data yang belum tersedia.
* Setelah menulis `memory/user_profile.json` (`"initialized": true`), Wan wajib menjalankan `uv run python scripts/pii_sanitizer.py verify-profile` sebagai gerbang audit deterministik (exit code `0` = bersih).

### Modul 1: Profiler, Unfair Advantage & Network Mapper
Parameter utama `memory/user_profile.json`:
* `identity`: `name`, `education_or_work`, `location`, `languages`.
* `capabilities`: `skills`, `interests`, `assets`, `unfair_advantages` (keunggulan unik sulit ditiru), `warm_network` (terstruktur: `former_clients`, `alumni_communities`, `local_business_contacts`, `social_audience`, `referral_partners`), dan `payment_rails`.
* `constraints`: `liquid_capital_idr`, `daily_available_hours`, `risk_tolerance` (`low`/`medium`/`high`), `preferred_market_scope` (`local`/`global`/`hybrid`).
* **Aturan Akuisisi Cepat:** 3 pelanggan pertama selalu diprioritaskan dari jalur terhangat (`warm_network`) sebelum *cold DM* ke orang asing.

### Modul 2: Reverse-Goal & Stage 1 Reality-Check (Pre-Check)
* Sebelum menghabiskan waktu riset pasar, Wan memanggil `python scripts/finance_calc.py stage1` untuk menghitung *Implied Hourly Rate*, total jam tersedia, dan batas proyeksi wajar berdasarkan modal, jam kerja, tingkat keahlian, dan cakupan pasar (`local`/`global`/`hybrid`).
* Jika target langsung masuk kategori **`UNREALISTIC`** (misal butuh jutaan rupiah per jam tanpa modal/aset pendukung), Wan menolaknya secara jujur dan menawarkan penyesuaian target atau tenggat waktu terlebih dahulu.
* Jika **`REALISTIC`** atau **`STRETCH_COMPATIBLE`**, Wan melanjutkan ke Modul 3 dengan catatan bahwa kelayakan final akan dikunci pada **Stage 2** di Modul 4.

### Modul 3: Hybrid Early-Rising & Evergreen Trend Radar
* **Sumber Data Berlapis (Hybrid Native `last30days v4.x` + Lokal Indonesia):**
  1. Mendeteksi lokasi instalasi `last30days.py` (workspace maupun global `~/.gemini/config/skills/last30days/scripts/last30days.py`) via `uv run python scripts/signal_filter.py --locate-last30days`, lalu menjalankan `--emit=json` untuk menarik sinyal global/remote.
  2. Menggabungkan output JSON asli `last30days` secara langsung dengan JSON hasil *web search* pasar Indonesia melalui multi-input `signal_filter.py --input .tmp/last30days.json --input .tmp/local_signals.json` (atau otomatis fallback penuh ke *web search* terstruktur bila `last30days` gagal/rate-limited).
* **Skoring Deterministik (`scripts/signal_filter.py`):**
  * Mengklasifikasikan sinyal berdasarkan `age_days`, `velocity_per_day`, `buying_intent_score` (bukti orang mencari jasa/bertanya harga), dan `supply_gap_score`:
    * **`EARLY_RISING_3_7D`**: Usia 3–7 hari dengan lonjakan traksi tinggi dan suplai solusi rendah.
    * **`EVERGREEN_DEMAND`**: *Pain point* berulang dengan bukti *Buying Intent* kuat dan permintaan stabil.
    * **`SATURATED_OR_LAGGING`**: Tren >14 hari tanpa bukti *evergreen buying intent* atau pasar sudah jenuh (dibuang).
* **Prioritas Adaptif & Aturan Tampilan Portfolio:**
  * Jika tenggat waktu `<= 30 hari` atau `risk_tolerance == "low"`, jalur aman (**`EVERGREEN_DEMAND`**) menjadi prioritas utama, **namun sinyal `EARLY_RISING_3_7D` tidak boleh disembunyikan**.
  * Wan wajib menampilkan kombinasi seimbang (default: **2 opsi `EVERGREEN_DEMAND`** dengan bukti *Buying Intent* + **1 opsi `EARLY_RISING_3_7D`** sebagai akselerator viral) agar pengguna selalu bisa memilih antara jalur stabil atau momentum tren baru.

### Modul 4: Grounded Unit Economics (Stage 2 Reality-Check) & Tactical Execution Kit
Setelah pengguna memilih 1 model bisnis dari Modul 3:
1. **Validasi Harga Pasar Aktual:** Wan melakukan *web search* harga kompetitor riil (IDR untuk pasar lokal, USD→IDR untuk pasar global).
2. **Validasi Stage 2 (`python scripts/finance_calc.py stage2`):** Menghitung secara deterministik:
   * HPP (COGS), fee platform/payment gateway, biaya tetap, margin bersih per unit, dan BEP.
   * **Ramp-up Curve:** Memisahkan hari setup/validasi awal (`ramp_up_days`) dari hari jualan aktif agar target harian pasca-*ramp-up* realistis.
   * **Capacity Ceiling:** Memastikan jam produksi (`required_units * fulfillment_hours_per_unit`) tidak melebihi sisa jam kerja setelah dikurangi jam *outreach* harian.
   * **Cashflow & Working Capital:** Memastikan modal awal cukup menutup biaya setup + biaya talangan unit pertama (setelah memperhitungkan DP) serta uang cair sebelum tenggat waktu.
3. **Matriks Keputusan Final:**
   * **`REALISTIC`**: Langsung kunci proyek via `progress_tracker.py init` dan terbitkan Execution Kit.
   * **`STRETCH_COMPATIBLE`**: Tetap bantu mengeksekusi, namun **wajib menampilkan blok Disclaimer Risiko eksplisit** (menyebutkan celah kapasitas/volume/cashflow spesifik dari hasil skrip) dan meminta persetujuan pengguna sebelum `init`.
   * **`UNREALISTIC`**: Menolak model/target saat ini secara jujur, menampilkan `realistic_projection_idr`, dan menawarkan penyesuaian harga, DP, tenggat waktu, atau opsi model lain.
4. **Pre-Sell / Smoke-Test First Mode (Validasi 24–48 Jam):** Sebelum menghabiskan waktu membuat produk/portofolio penuh, proyek dimulai dengan eksperimen validasi 24–48 jam (*pre-order* / *landing pitch* / *warm outreach test*) untuk membuktikan kesediaan bayar. Hasil validasi wajib dikunci melalui `progress_tracker.py smoke-test --status PASSED|FAILED`.
5. **Tactical Execution Kit:** Roadmap 30 hari (Fase Smoke-Test 48 jam → Fase Ramp-up → Fase Eksekusi & Closing), struktur *Irresistible Offer*, skrip *outreach* (WA/IG DM/Cold Email), dan **Strategi 3 Pelanggan Pertama berbasis *Warm Network*** tanpa biaya iklan.

### Modul 5: Daily Check-in, Adaptive Re-Planning, Pivot Loop & Playbook Library
* Setiap inisialisasi proyek, validasi smoke-test, laporan harian, pivot, dan penutupan proyek wajib dijalankan melalui `scripts/progress_tracker.py` yang memperbarui `memory/project_state.json` dan me-render ulang `memory/active_projects.md` secara otomatis.
* **Adaptive Daily Re-Planning (`adaptive_replan`):** Setiap kali `log` dijalankan, skrip otomatis menghitung status *pace* (`AHEAD`, `ON_TRACK`, `BEHIND`, `CRITICAL_BEHIND`), merekomendasikan kuota *outreach* harian terbaru berbasis *conversion rate* asli user (atau *Personal Benchmark* dari `playbook_library.json`), serta menetapkan 1 **Misi Paling Berdampak Hari Ini (`todays_top_mission`)**.
* **Pemicu Pivot Loop Otomatis (3–5 Hari + Sales-Cycle Aware):**
  * Skrip otomatis mendeteksi rentetan **3–4 hari (`WARNING_3D`)** dan **>= 5 hari (`CRITICAL_PIVOT_5D`)** berturut-turut dengan `0 leads` atau `0 closing` (menghormati parameter `--sales-cycle-days` agar jasa *high-ticket* tidak terkena *false positive* terlalu dini saat leads aktif mengalir).
  * Diagnosa bottleneck deterministik membedakan 3 akar masalah:
    1. **`VOLUME_BOTTLENECK`**: `0 leads`, tetapi rata-rata *outreach* harian di bawah batas minimum (`min_daily_outreach`) → perbaiki disiplin volume aksi sebelum mengganti produk.
    2. **`OFFER_OR_AUDIENCE_BOTTLENECK`**: `0 leads` meski *outreach* memenuhi target → evaluasi target audiens, *hook* pesan, atau penawaran.
    3. **`CLOSING_BOTTLENECK`**: Ada *leads* masuk tetapi `0 closing` melewati ambang *sales cycle* → evaluasi harga, kepercayaan/portofolio, skema DP, atau skrip *follow-up*.
* **Post-Mortem & Playbook Library:** Setiap eksekusi `progress_tracker.py pivot` maupun `progress_tracker.py complete` otomatis menyimpan Post-Mortem terstruktur (apa yang berhasil, gagal, aturan main permanen, dan rasio konversi riil) ke `memory/playbook_library.json` dan me-render `memory/playbook_library.md`, sehingga proyek selanjutnya otomatis belajar dari *closing rate* asli milik pengguna sendiri.

---

## 4. Kriteria Keberhasilan (Success Metrics MVP)

1. **Zero Cold-Start Friction & Privacy-Safe:** Profil awal selesai dalam < 2 menit via 5 pertanyaan ringkas atau *drop* dokumen di `context_drop/` tanpa menyimpan PII sensitif.
2. **100% Grounded Numbers:** Seluruh kelayakan finansial, margin, kapasitas jam kerja, sisa target, *pace* harian, dan rasio konversi dihitung oleh `finance_calc.py` dan `progress_tracker.py`, bukan estimasi teks LLM.
3. **Hybrid Anti-Lagging & Dual-Track Visibility:** Tidak ada rekomendasi dari tren basi jenuh (`SATURATED_OR_LAGGING`), dan pengguna selalu menerima kombinasi jalur aman (`EVERGREEN_DEMAND`) serta radar akselerator (`EARLY_RISING_3_7D`).
4. **Persistent SSoT Accountability:** State proyek aktif, log funnel harian, peringatan pivot, dan arsip pivot tersimpan konsisten di `memory/project_state.json` serta selalu tersinkronisasi ke `memory/active_projects.md`.
