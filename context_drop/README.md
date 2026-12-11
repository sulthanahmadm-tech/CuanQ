# Context Dropzone (`context_drop/`)

Taruh file referensi pribadimu di folder ini (CV, resume, daftar portofolio, atau catatan keahlian/aset) agar **Wan** dapat mengekstrak profilmu secara otomatis saat *Cold Start Onboarding* (Modul 0).

## Format yang Didukung
- Dokumen teks & data (`.md`, `.txt`, `.csv`, `.json`) — dipindai & disanitasi otomatis oleh `scripts/pii_sanitizer.py scan-dir`.
- Microsoft Word (`.docx`) — diekstrak & disanitasi otomatis oleh `scripts/pii_sanitizer.py scan-dir` tanpa dependensi eksternal.
- PDF (`.pdf`) — dibaca oleh Wan via `read_file`, lalu teks ringkasannya disaring melalui `scripts/pii_sanitizer.py sanitize --stdin`.

## Gerbang Privasi PII Deterministik
1. Folder ini sudah dikonfigurasi di `.gitignore` (kecuali `README.md` ini) agar dokumen pribadimu tidak pernah ter-commit ke repositori Git.
2. Sebelum data masuk ke profil, **`scripts/pii_sanitizer.py`** secara otomatis meredaksi **NIK/KTP, NPWP, nomor rekening bank, nomor HP/WA, email pribadi, dan alamat rumah lengkap**.
3. Setelah `memory/user_profile.json` diperbarui, Wan wajib menjalankan `uv run python scripts/pii_sanitizer.py verify-profile` untuk memastikan **0 kebocoran PII** di memori lokal.
