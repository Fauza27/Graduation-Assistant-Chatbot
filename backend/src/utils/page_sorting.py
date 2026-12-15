"""Urutan halaman buku panduan: angka lebih dulu (menurut nilainya), lalu selain angka."""


def smart_page_sort_key(page: str) -> tuple:
    """Kunci urut satu label halaman.

    "2" -> (0, 2), "12-13" -> (0, 12), "iv" -> (1, "iv"); jadi "2" < "12-13" < "20" < "iv".
    """
    page = page.strip()
    first_number = page.split("-")[0].strip()
    if first_number.isdigit():
        return (0, int(first_number))
    return (1, page.lower())
