"""Nama keempat panduan dan cara mengenalinya dari kalimat mahasiswa."""

import re

# Nama baku panduan -> kode yang disimpan pada kolom `domain` di basis data.
GUIDE_CODES = {
    "Penulisan Ilmiah": "PI",
    "KKP": "KKP",
    "Skripsi": "SKRIPSI",
    "Tugas Akhir Non Skripsi": "NON_SKRIPSI",
}

# Istilah jalur TA Non-Skripsi (karya ilmiah, profesional, wirausaha). Dipakai hanya bila
# pertanyaan tidak menyebut nama panduan mana pun.
NON_SKRIPSI_TRACK_TERMS = (
    "karya ilmiah",
    "prosiding",
    "jalur profesional",
    "pekerja profesional",
    "it profesional",
    "wirausaha",
    "startup",
    "business model canvas",
)

# Pola regex nama panduan yang disebut eksplisit oleh mahasiswa.
# Urutan penting: Non-Skripsi diperiksa lebih dulu agar kata "skripsi" di dalam "non skripsi"
# tidak terbaca sebagai Skripsi. \b = batas kata, sehingga "pi" di dalam kata "tipis" tidak dianggap PI.
DOMAIN_PATTERNS = {
    "Tugas Akhir Non Skripsi": (
        r"\b(?:tugas\s+akhir\s+)?non[\s-]*skripsi\b|"
        r"\bjalur\s+(?:karya ilmiah|(?:pekerja\s+)?profesional|wirausaha)\b"
    ),
    "Skripsi": r"\bskripsi\b",
    "Penulisan Ilmiah": r"\b(?:pi|penulisan ilmiah|penelitian ilmiah)\b",
    "KKP": r"\b(?:kkp|kuliah kerja prakt[ie]k|magang)\b",
}


# Mengembalikan daftar panduan yang disebut. Setiap pola yang cocok dihapus dari teks sebelum
# pola berikutnya diperiksa, agar satu sebutan tidak dihitung dua kali.
def explicit_domains(text: str) -> tuple[str, ...]:
    """Daftar panduan yang disebut eksplisit, tanpa menebak dari topik pertanyaan."""
    remaining = text
    domains = []
    for domain, pattern in DOMAIN_PATTERNS.items():
        if re.search(pattern, remaining, re.IGNORECASE):
            domains.append(domain)
            remaining = re.sub(pattern, " ", remaining, flags=re.IGNORECASE)
    return tuple(domains)
