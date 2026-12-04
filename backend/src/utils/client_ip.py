"""Alamat IP klien untuk rate limiting di belakang proxy Cloud Run."""

from starlette.requests import Request


def client_ip(request: Request) -> str:
    """Kembalikan IP klien yang ditambahkan oleh proxy terdepan.

    Di Cloud Run, koneksi ke container selalu datang dari alamat internal
    proxy Google, sehingga ``request.client.host`` sama untuk semua pengguna.
    Proxy menambahkan IP pemanggil sebagai entri TERAKHIR ``X-Forwarded-For``.
    Entri di depannya bisa dikarang oleh klien, jadi hanya entri terakhir yang
    dipakai. Tanpa header (misalnya saat development lokal) dipakai IP koneksi.
    """
    forwarded_for = request.headers.get("x-forwarded-for", "")
    last_hop = forwarded_for.rsplit(",", 1)[-1].strip()
    if last_hop:
        return last_hop
    return getattr(request.client, "host", None) or "unknown"
