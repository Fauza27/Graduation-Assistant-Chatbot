"""Worker ekstraksi pedoman: PDF menjadi chunk parent/child siap embedding.

Paket ini sengaja berdiri sendiri dari layanan chatbot utama. Dependensi berat
(Docling) hanya dipakai di sini dan dicatat di requirements.txt paket ini, bukan
di requirements.txt backend utama. Lihat README.md.
"""
