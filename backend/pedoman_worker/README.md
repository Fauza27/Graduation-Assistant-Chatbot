# Worker Ekstraksi Pedoman

Mengubah PDF buku pedoman menjadi chunk `parent`/`child` siap embedding, dengan
format JSON yang sama seperti data pedoman yang sudah dipakai pipeline sekarang
(`backend/src/ingestion/loader.py`).

## Kenapa paket terpisah

Mesin parsing (Docling) menarik PyTorch dan model tata letak (~500 MB). Kalau
digabung ke layanan chatbot utama, setiap cold start ikut lambat dan RAM minimal
naik ke ~4 GB, padahal parsing hanya aksi admin sesekali. Maka:

- Dependensi Docling dicatat di `requirements.txt` paket ini, **bukan** di
  `backend/requirements.txt`.
- Target deploy: **Cloud Run Job** on-demand (scale-to-zero), bukan layanan kedua
  yang nyala terus, bukan pula bagian dari layanan chatbot.
- Kode ditulis portabel: bisa jadi Cloud Run Job sekarang, atau worker on-demand
  di server kampus nanti, tanpa tulis ulang.

## Alur

```
PDF pedoman
  -> Docling (OCR mati; pedoman lahir-digital)           docling_adapter.py
  -> pascaproses hierarki judul + gabung tabel terpotong  hierarchy.py (+ menyusul)
  -> chunking parent/child (child: HybridChunker)         (menyusul)
  -> JSON parent/child + gambar                           run.py
```

Keluaran JSON lalu ditinjau admin (Tahap 3), baru di-embed dan disimpan sebagai
satu **versi** pedoman (Tahap 1 sudah menyiapkan skema versinya).

## Catatan dari uji kelayakan

- OCR dimatikan untuk pedoman lahir-digital; nyalakan hanya untuk PDF hasil pindai.
- Docling meratakan semua judul jadi satu tingkat; hierarki dibangun ulang dari
  penomoran di `hierarchy.py`.
- Teks di dalam diagram tidak terbaca Docling. Perlu OCR khusus atau dilengkapi
  admin di halaman pratinjau.
- Model sebaiknya dipanggang ke image saat build, jangan diunduh saat jalan.

## Status

- `hierarchy.py`: inti penyusunan ulang hierarki + pengelompokan parent/child.
  Sudah diuji (`backend/tests/test_pedoman_hierarchy.py`), tanpa butuh Docling.
- `docling_adapter.py`, `run.py`, chunking: menyusul, divalidasi end-to-end saat
  penyiapan Cloud Run Job.
