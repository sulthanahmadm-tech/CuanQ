# Context Dropzone (`context_drop/`)

Taruh file referensi pribadimu di folder ini (CV, resume, daftar portofolio, atau catatan keahlian/aset) agar **Wan** dapat mengekstrak profilmu secara otomatis saat *Cold Start Onboarding* (Modul 0).

## Format yang Didukung
- Dokumen teks & Markdown (`.md`, `.txt`)
- PDF (`.pdf`)
- Catatan proyek / daftar aset / ringkasan pengalaman kerja

## Aturan Privasi & Keamanan (PII Guard)
- Folder ini sudah dikonfigurasi di `.gitignore` (kecuali `README.md` ini) agar dokumen pribadimu tidak ikut ter-commit ke repositori Git.
- Saat membaca file di folder ini, **Wan** hanya mengekstrak keahlian, pengalaman, bahasa, dan aset kerja. Data sensitif seperti **NIK, alamat rumah lengkap, nomor HP/WA pribadi, dan nomor rekening** dilarang disimpan ke `memory/user_profile.json`.
