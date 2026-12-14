# Pedoman Gaya Kode

Dokumen ini menetapkan satu gaya penulisan agar setiap berkas mengikuti pola
yang sama, dan agar keputusan di balik kode dapat dijelaskan. Backend memakai
Python, frontend memakai TypeScript dan React.

Prinsip utama mengikuti kebiasaan industri: **kode menjelaskan _bagaimana_,
komentar menjelaskan _mengapa_.** Komentar tidak mengulang apa yang sudah jelas
dari kode, melainkan menerangkan alasan, asumsi, atau keanehan yang tidak
tampak dari kode itu sendiri.

## 1. Alat yang menegakkan gaya

| Lapisan | Alat | Perintah |
| --- | --- | --- |
| Python | ruff (format + lint) | `ruff format .` lalu `ruff check .` |
| TypeScript | eslint + `tsc` | `npm run lint` lalu `npx tsc --noEmit` |

Format tidak diatur manual. Panjang baris, kutip, dan urutan impor diserahkan
ke ruff dan eslint supaya seragam tanpa perdebatan.

## 2. Susunan tiap berkas

Urutan dari atas ke bawah dibuat sama untuk semua berkas:

1. Docstring/komentar header: satu kalimat tentang tanggung jawab berkas.
2. Impor: pustaka standar, lalu pihak ketiga, lalu modul proyek (diatur ruff).
3. Konstanta dan konfigurasi tingkat modul.
4. Tipe data dan model (`class`, `BaseModel`, `interface`, `type`).
5. Fungsi publik, lalu fungsi pembantu privat di bawahnya.

## 3. Penamaan

- Nama menjelaskan tanggung jawab yang teramati, misalnya `build_query_plan`,
  bukan `process` atau `handle`.
- Python: `snake_case` untuk fungsi dan variabel, `PascalCase` untuk kelas,
  `UPPER_CASE` untuk konstanta. Awalan `_` menandai fungsi privat modul.
- TypeScript: `camelCase` untuk fungsi dan variabel, `PascalCase` untuk komponen
  dan tipe.
- Hindari singkatan yang tidak lazim. Lebih baik nama panjang yang jelas.

## 4. Dokumentasi

- **Setiap modul** diawali docstring/komentar satu kalimat.
- **Setiap fungsi publik dan kelas** punya docstring. Fungsi Python memakai
  anotasi tipe lengkap, sehingga docstring cukup menerangkan maksud, bukan tipe.
- Docstring ditulis dalam bahasa Indonesia, kalimat utuh, menerangkan maksud
  dan efek samping penting (misalnya menulis ke basis data atau mencabut cookie).
- Fungsi pembantu yang sangat pendek dan namanya sudah jelas boleh tanpa
  docstring, tetapi tetap boleh diberi bila alasannya tidak terlihat.

## 5. Komentar dalam kode

- Tulis komentar hanya saat kode tidak dapat menjelaskan dirinya sendiri:
  solusi untuk kasus khusus, pertimbangan kinerja, urutan yang penting, atau
  aturan dari pihak luar (OpenAI, Supabase, aturan penelitian).
- Jangan menarasikan tiap baris. Komentar yang hanya mengulang kode justru
  menambah beban pemeliharaan dan cepat usang.
- Bila kode terasa perlu komentar panjang agar dimengerti, pertimbangkan menulis
  ulang kodenya lebih jelas lebih dahulu.
- Komentar lama berbahasa Indonesia dipertahankan dan diperbarui saat kodenya
  berubah.

## 6. Pesan kesalahan dan log

- Pesan yang dilihat pengguna (field `detail` pada HTTP, teks di UI) ditulis
  dalam bahasa Indonesia yang sopan dan tidak membocorkan detail internal.
- Log boleh berbahasa Inggris teknis, tetapi tidak memuat token, kata sandi,
  atau isi pertanyaan pengguna secara utuh.

## 7. Batasan khusus skripsi

- Fungsi yang diuji white-box, yaitu `build_query_plan`, `verify_session_owner`,
  dan `review_turn`, boleh ditambah docstring atau komentar, tetapi **alur
  cabangnya tidak diubah** agar hasil pengujian pada naskah tetap berlaku.
- Data penelitian yang tersimpan (metrik request, sesi percakapan, telaah) tidak
  diubah bentuknya.
