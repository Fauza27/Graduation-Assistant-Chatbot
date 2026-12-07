# Konvensi urutan kode dalam satu file

Setiap file Python di `backend/src` dibaca dari atas ke bawah seperti artikel
berita: judul dan inti cerita dulu, rincian menyusul di bawahnya.

## Urutan dalam satu file

1. Docstring modul, lalu `import`.
2. Konstanta, `logger`, `settings`, dan objek tingkat modul lain.
3. Tipe yang dipakai di tanda tangan fungsi: dataclass, Enum, exception, model Pydantic, dan kelas utama.
4. Fungsi inti (pintu masuk modul): endpoint FastAPI atau fungsi publik utama.
5. Fungsi pembantu yang dipanggil fungsi inti, sesuai urutan pemanggilannya.
   Pemanggil selalu di atas, yang dipanggil di bawah (*stepdown rule*).
6. Di dalam kelas: atribut, `__init__`, metode publik, lalu metode privat (`_nama`) sesuai urutan pemanggilan.

## Contoh

```python
def chat(question):                 # inti: dibaca lebih dulu
    plan = _prepare_plan(question)
    return _answer_from_plan(plan)

def _prepare_plan(question): ...    # pembantu pertama yang dipanggil

def _answer_from_plan(plan): ...    # pembantu kedua
```

## Pengecualian karena aturan Python

Python mengeksekusi file dari atas saat di-`import`, jadi beberapa hal harus tetap di atas pemakainya:
kelas induk, decorator, nilai default argumen (termasuk `Depends(fungsi)`), dan variabel modul yang
langsung memanggil atau menyimpan fungsi (misalnya `app = create_app()`, yang karena itu berada di bawah).
Urutan endpoint FastAPI juga tidak diubah karena menentukan pencocokan rute.

## Sumber

- Robert C. Martin, *Clean Code* (2008), bab 5 "Formatting": *vertical ordering*, *the newspaper metaphor*,
  dan bab 3 "Functions": *the stepdown rule*.
- PEP 8 hanya mengatur letak `import`, konstanta, dan baris kosong; PEP 8 tidak menentukan urutan fungsi.

Pengurutan ini hanya memindahkan blok kode. Isi setiap fungsi tidak berubah.
