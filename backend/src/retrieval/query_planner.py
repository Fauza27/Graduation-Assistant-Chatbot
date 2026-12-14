"""Build an explicit retrieval plan from a user question and memory."""

# Berkas ini menyusun "rencana pencarian" (QueryPlan) sebelum dokumen dicari di buku panduan.
# Fungsi utamanya, build_query_plan(), adalah fungsi pertama yang diuji white box
# (Pseudocode 1, Gambar 4.12, simpul Q1-Q17, kasus WB01-WB04, WB15-WB18, WB22, WB23).
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from src.generation.intent_classifier.reformulator import (
    RewriteMethod,
    needs_rewrite,
    normalize_query,
    reformulate_query,
)
from src.generation.memory import ConversationMemory
from src.retrieval.domains import DOMAIN_PATTERNS, explicit_domains


# Jenis rencana: SIMPLE = satu kueri pencarian; COMPLEX = lebih dari satu kueri
# (pertanyaan dipecah, atau dicari di dua panduan sekaligus).
class QueryComplexity(str, Enum):
    SIMPLE = "simple"
    COMPLEX = "complex"


# Tipe fungsi reformulasi: menerima (pertanyaan, memori) lalu mengembalikan (pertanyaan baru, metode).
# Dijadikan parameter agar saat uji white box fungsi ini bisa diganti Mock (tanpa memanggil LLM).
RewriteFunction = Callable[
    [str, ConversationMemory],
    tuple[str, RewriteMethod],
]

# Batas jumlah kueri hasil pemecahan satu pertanyaan, agar pencarian tidak terlalu banyak dan lambat.
MAX_SEARCH_QUERIES = 3

# _CLAUSE_START: daftar kata tanya yang menandai awal klausa (pertanyaan) baru.
# Ini potongan pola (belum di-compile) yang dipakai ulang di _CLAUSE_SEPARATOR dan decompose_query().
# Contoh: "Apa syarat KKP dan kapan jadwal pendaftarannya?" -> klausa kedua diawali "kapan".
_CLAUSE_START = (
    r"(?:apa|apakah|bagaimana|berapa|kapan|siapa|"
    r"di\s+mana|dimana|mengapa|adakah)\b"
)
# _CLAUSE_SEPARATOR: pemisah antarklausa, yaitu koma/titik koma (boleh diikuti "dan"/"serta")
# atau kata "dan"/"serta", TETAPI hanya jika tepat sesudahnya ada kata tanya (lookahead (?=...)).
# Jadi "dosen pembimbing dan penguji" tidak dipecah karena setelah "dan" bukan kata tanya.
_CLAUSE_SEPARATOR = re.compile(
    rf"(?:[,;]\s*(?:(?:dan|serta)\s+)?|"
    rf"\s+(?:dan|serta)\s+)(?={_CLAUSE_START})",
    re.IGNORECASE,
)
# _CONTEXT_PREFIX: kata keterangan di awal kalimat (dalam, pada, untuk, kalau, jika, setelah, ...).
# Agar "Untuk KKP, apa syaratnya dan kapan daftarnya?" tidak menjadikan "Untuk KKP" kueri tersendiri;
# potongan keterangan itu digabung dengan klausa sesudahnya.
_CONTEXT_PREFIX = re.compile(
    r"^(?:dalam|pada|untuk|di|kalau|jika|bila|apabila|setelah|sebelum|saat|ketika)\b",
    re.IGNORECASE,
)
# _COMPARISON: kata yang menandai pertanyaan perbandingan (bandingkan, perbedaan, beda, dibanding, versus, vs).
_COMPARISON = re.compile(
    r"\b(?:bandingkan|perbandingan|perbedaan|bedanya|beda|dibanding(?:kan)?|versus|vs)\b",
    re.IGNORECASE,
)
# _COMPARISON_SEPARATOR: kata penghubung di antara dua hal yang dibandingkan
# (dengan, dibandingkan dengan, dan, versus, vs). Dipakai membelah kalimat menjadi bagian kiri dan kanan.
_COMPARISON_SEPARATOR = re.compile(
    r"\s+(?:(?:dibanding(?:kan)?\s+)?dengan|dibanding(?:kan)?|dan|versus|vs\.?)\s+",
    re.IGNORECASE,
)
# _PAGE_COUNT: pertanyaan tentang jumlah/panjang halaman naskah. Jika yang ditanya halaman proposal,
# topik pencarian diperjelas menjadi "untuk seminar proposal" karena ketentuannya ada di bagian itu.
_PAGE_COUNT = re.compile(r"\b(?:jumlah halaman|berapa halaman|panjang naskah)\b", re.IGNORECASE)
# _TRANSCRIPT: kata "transkrip" atau "transkripnya".
_TRANSCRIPT = re.compile(r"\btranskrip(?:nya)?\b", re.IGNORECASE)
# _GRADE_POSTING: kata kerja kemunculan nilai (muncul, tampil, masuk, tercantum, ...).
# Bersama _TRANSCRIPT dan kata "nilai", menandai pertanyaan seperti "kapan nilai PI muncul di transkrip?".
_GRADE_POSTING = re.compile(
    r"\b(?:muncul|tampil|ditampilkan|masuk|keluar|tercantum|dicantumkan|pencantuman|tercatat)\b",
    re.IGNORECASE,
)
# _GENERIC_EXAM (simpul Q10): istilah ujian/seminar yang disebut tanpa nama kegiatan
# (seminar, seminar proposal/hasil, ujian, pendadaran). Lookahead (?=...) mensyaratkan istilah itu berada
# di akhir kalimat/sebelum tanda baca atau diikuti kata umum (saya, itu, kapan, sejak, ...),
# sehingga "seminar KKP" atau "ujian PI" tidak dianggap umum.
_GENERIC_EXAM = re.compile(
    r"\b(?:seminar(?:\s+(?:proposal|hasil))?|ujian(?:\s+pendadaran)?|pendadaran)(?:nya)?"
    r"(?=\s*[?.!,;]|$|\s+(?:saya|itu|ini|tersebut|yang|akan|harus|dilaksanakan|"
    r"berapa|kapan|sejak|setelah|sebelum)\b)",
    re.IGNORECASE,
)
# _EXAM_PROCEDURE (simpul Q11): kata yang meminta ketentuan/prosedur (syarat, berkas, daftar, batas,
# tenggat, kapan, jadwal, berapa lama/hari/minggu). Hanya pertanyaan prosedur yang perlu klarifikasi
# karena ketentuannya berbeda di tiap panduan; pertanyaan definisi "Apa itu seminar?" (WB17) tidak.
_EXAM_PROCEDURE = re.compile(
    r"\b(?:syarat|persyaratan|berkas|daftar|mendaftar|pendaftaran|batas|tenggat|"
    r"paling\s+lambat|kapan|jadwal|berapa\s+(?:lama|hari|minggu))\b",
    re.IGNORECASE,
)
# Kalimat klarifikasi yang dikirim ke mahasiswa bila kegiatannya belum jelas (simpul Q12).
_EXAM_CLARIFICATION = (
    "Apakah yang Anda maksud PI, KKP, TA Skripsi, atau TA Non-Skripsi?"
)
# _TA_STAGE (simpul Q3): tahap Tugas Akhir (seminar proposal, seminar hasil, pendadaran), boleh berakhiran -nya.
# Tahap ini khas TA, jadi bila jalur belum disebut sistem langsung mencari di Panduan Skripsi dan Non-Skripsi (Q5).
# "sempro", "semhas", dan "pdd" sudah diubah ke nama lengkap oleh normalize_query() sebelum pola ini dipakai.
_TA_STAGE = re.compile(
    r"\b(?:seminar\s+(?:proposal|hasil)|pendadaran)(?:-?nya)?\b",
    re.IGNORECASE,
)
# Dua panduan TA yang dicari bersamaan bila jalur TA belum dipilih (cabang Q5).
_TA_GUIDES = ("Skripsi", "Tugas Akhir Non Skripsi")
# Pertanyaan susulan yang ditambahkan aplikasi setelah jawaban agar mahasiswa memilih jalur TA.
TA_GUIDE_FOLLOW_UP = "Apakah yang Anda maksud TA Skripsi atau TA Non-Skripsi?"

# _DOMAIN_TERMS: pasangan (nama baku, daftar sebutan) untuk tiap panduan.
# Dipakai decompose_query() untuk menempelkan nama panduan ke klausa hasil pemecahan,
# mis. "kapan jadwalnya" menjadi "kapan jadwalnya terkait KKP".
# Non-Skripsi sengaja diletakkan pertama agar kata "skripsi" di dalam "non skripsi" tidak terhitung Skripsi.
_DOMAIN_TERMS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "tugas akhir non skripsi",
        (
            "tugas akhir non skripsi",
            "non skripsi",
            "non-skripsi",
            "nonskripsi",
        ),
    ),
    (
        "Penulisan Ilmiah",
        ("penulisan ilmiah", "laporan pi", "ujian pi", "seminar pi"),
    ),
    (
        "KKP",
        ("kkp", "kuliah kerja praktik", "kuliah kerja praktek"),
    ),
    (
        "skripsi",
        ("skripsi", "tugas akhir skripsi", "proposal skripsi"),
    ),
)

# _NON_SKRIPSI_TRACK_TERMS: istilah jalur TA Non-Skripsi (karya ilmiah, profesional, wirausaha).
# Jika tidak ada nama panduan tetapi istilah ini muncul, pertanyaan dianggap milik TA Non-Skripsi.
_NON_SKRIPSI_TRACK_TERMS = (
    "jalur karya ilmiah",
    "karya ilmiah",
    "prosiding",
    "jalur profesional",
    "pekerja profesional",
    "it profesional",
    "jalur wirausaha",
    "wirausaha",
    "startup",
    "business model canvas",
)

# QueryPlan: wadah hasil perencanaan yang diteruskan ke tahap retrieval dan generation.
# frozen=True artinya isinya tidak bisa diubah setelah dibuat.
@dataclass(frozen=True)
class QueryPlan:
    """Seluruh bentuk query yang dibutuhkan oleh retrieval pipeline."""

    # original_query      : pertanyaan asli, hanya spasi di tepi yang dibuang.
    # normalized_query    : hasil normalize_query() (PI -> Penulisan Ilmiah, sempro -> seminar proposal, ...).
    # resolved_query      : pertanyaan mandiri setelah rujukan ke riwayat diselesaikan.
    # search_queries      : satu atau beberapa kueri yang benar-benar dicari di basis data.
    # rerank_query        : kueri untuk menilai ulang kandidat dokumen (reranker).
    # rewrite_method      : NONE (tidak diubah), RULE (diubah dengan aturan), LLM (ditulis ulang model).
    # complexity / is_decomposed : apakah kueri lebih dari satu.
    # clarification       : teks klarifikasi bila kegiatan belum jelas; None bila tidak perlu.
    # ta_guide_unselected : True bila tahap TA disebut tanpa jalur (cabang Q5).
    original_query: str
    normalized_query: str
    resolved_query: str # Pertanyaan setelah konteks sebelumnya diselesaikan.
    search_queries: tuple[str, ...]
    rerank_query: str
    rewrite_method: RewriteMethod
    complexity: QueryComplexity = QueryComplexity.SIMPLE
    is_decomposed: bool = False
    clarification: str | None = None
    ta_guide_unselected: bool = False

    # Kunci cache retrieval: gabungan seluruh kueri pencarian.
    @property
    def cache_key(self) -> str:
        """Representasi stabil dari seluruh query yang memengaruhi retrieval."""
        return "\n".join(self.search_queries)


# FUNGSI YANG DIUJI WHITE BOX (Pseudocode 1, Gambar 4.12). Label Q1-Q17 mengacu ke Tabel 4.11.
def build_query_plan(
    question: str,
    memory: ConversationMemory,
    # Bawaannya reformulate_query (memanggil LLM). Pada uji white box diganti Mock agar hasilnya pasti
    # dan jumlah pemanggilannya (calls) bisa dihitung.
    rewrite: RewriteFunction = reformulate_query,
) -> QueryPlan:
    """Normalize dan selesaikan referensi percakapan sebelum retrieval."""
    # Persiapan sebelum Q1: buang spasi tepi, lalu seragamkan istilah
    # (mis. "PI" -> "Penulisan Ilmiah", "sempro" -> "seminar proposal").
    original_query = question.strip()
    normalized_query = normalize_query(original_query)
    resolved_query = normalized_query #Menetapkan hasil normalisasi sebagai pertanyaan awal yang sudah diproses.
    # NONE = belum diubah; berubah bila cabang Q2 (RULE) atau Q8 (hasil fungsi rewrite) dilalui.
    rewrite_method = RewriteMethod.NONE

    clarified_query = _resume_after_clarification(normalized_query, memory) #memeriksa apakah pengguna sedang menjawab pertanyaan klarifikasi sebelumnya.
    # Q1: apakah pesan ini balasan atas klarifikasi sebelumnya? Ya -> Q2, Tidak -> Q3.
    if clarified_query:
        # Q2: pakai pertanyaan sebelumnya + panduan yang baru dipilih (metode RULE, tanpa LLM). Contoh WB15.
        resolved_query, rewrite_method = clarified_query, RewriteMethod.RULE
    # Q3: menyebut seminar proposal/hasil/pendadaran? Q4: panduan tidak disebut eksplisit?
    # Keduanya Ya -> Q5. Jika Q3 atau Q4 Tidak -> lanjut ke Q6.
    elif _TA_STAGE.search(normalized_query) and not explicit_domains(normalized_query):
        # memeriksa apakah pertanyaan menyebut tahap tugas akhir seperti seminar proposal,
        # dan tanpa menyebut jenis tugas akhirnya.

        # Q5: buang tanda tanya/titik di akhir, lalu buat dua kueri:
        # "... terkait Skripsi" dan "... terkait Tugas Akhir Non Skripsi".
        # Fungsi langsung selesai (Q17) tanpa reformulasi dan tanpa klarifikasi. Contoh WB22.
        topic = normalized_query.rstrip(" ?.!").rstrip()
        return QueryPlan(
            original_query=original_query,
            normalized_query=normalized_query,
            resolved_query=normalized_query,
            search_queries=tuple(f"{topic} terkait {guide}" for guide in _TA_GUIDES), # membuat dua query
            rerank_query=f"{topic} terkait {' dan '.join(_TA_GUIDES)}",
            rewrite_method=RewriteMethod.RULE,
            complexity=QueryComplexity.COMPLEX,
            is_decomposed=True,
            ta_guide_unselected=True,
        )
    # Q6: perlu ditulis ulang? (needs_rewrite: tidak menyebut panduan, atau memakai kata rujukan itu/ini/-nya)
    # Q7: ada riwayat percakapan? Keduanya Ya -> Q8. Salah satu Tidak -> Q9 tanpa reformulasi.
    elif needs_rewrite(normalized_query) and memory.has_prior_context:
        # Q8: tulis ulang menjadi pertanyaan mandiri berdasarkan riwayat. Contoh WB03.
        resolved_query, rewrite_method = rewrite(normalized_query, memory)

    # Q9 (bagian 1): pecah resolved_query bila memuat lebih dari satu pertanyaan (lihat decompose_query).
    search_queries = decompose_query(resolved_query)
    
    # Q9-Q12: klarifikasi hanya disiapkan bila ketiga syarat terpenuhi:
    #   Q9 panduan belum disebut, Q10 menyebut ujian/seminar secara umum, Q11 meminta prosedur/ketentuan.
    # Karena `and` berhenti di syarat pertama yang salah, tiap syarat menjadi simpul tersendiri di grafik.
    clarification = None
    if (
        not explicit_domains(resolved_query)
        and _GENERIC_EXAM.search(normalized_query)
        and _EXAM_PROCEDURE.search(normalized_query)
    ):
        # Q12: siapkan pertanyaan klarifikasi pilihan kegiatan. Contoh WB16.
        clarification = _EXAM_CLARIFICATION

    # Q13-Q16: tentukan tipe rencana lalu kembalikan hasilnya (Q16), fungsi selesai (Q17).
    return QueryPlan(
        original_query=original_query,
        normalized_query=normalized_query,
        resolved_query=resolved_query,
        search_queries=search_queries,
        rerank_query=resolved_query,
        rewrite_method=rewrite_method,
        # Q13: lebih dari satu kueri? Ya -> Q14 COMPLEX (contoh WB04), Tidak -> Q15 SIMPLE.
        complexity=(
            QueryComplexity.COMPLEX
            if len(search_queries) > 1
            else QueryComplexity.SIMPLE
        ),
        is_decomposed=len(search_queries) > 1,
        clarification=clarification,
    )


# _resume_after_clarification: memulihkan pertanyaan lama ketika mahasiswa hanya membalas nama panduan.
# Contoh percakapan:
#   Mahasiswa: Apa saja persyaratan seminar proposal?
#   Chatbot  : Apakah yang Anda maksud PI, KKP, TA Skripsi, atau TA Non-Skripsi?
#   Mahasiswa: KKP.
#   Hasil    : Apa saja persyaratan seminar proposal terkait KKP?
def _resume_after_clarification(query: str, memory: ConversationMemory) -> str | None:
    """Restore the pending question when the user supplies just the guide."""
    answer = (memory.get_last_answer() or "").strip() # membaca jawaban terakhir
    # True bila jawaban terakhir diakhiri pertanyaan pilihan jalur TA (dari cabang Q5).
    after_ta_answer = answer.endswith(TA_GUIDE_FOLLOW_UP)

    # memeriksa apakah jawaban terakhir merupakan pertanyaan klarifikasi
    if answer != _EXAM_CLARIFICATION and not after_ta_answer:
        return None

    # mengidentifikasi domain dari jawaban pengguna
    domains = explicit_domains(query)
    # Balasan harus menyebut tepat satu panduan; nol atau dua panduan berarti bukan balasan klarifikasi.
    if len(domains) != 1:
        return None

    domain = domains[0]
    # Setelah ditanya jalur TA, hanya Skripsi atau Non-Skripsi yang diterima.
    if after_ta_answer and domain not in _TA_GUIDES:
        return None
    # Pastikan balasannya memang singkat: hanya nama panduan dengan kata pengisi opsional
    # ("KKP", "yang KKP", "TA Skripsi saja"). Kalimat lain seperti "KKP itu apa?" dianggap pertanyaan baru.
    reply = query.strip(" ?.!")
    if not re.fullmatch(
        rf"(?:(?:yang|untuk|maksud saya|jalur|ujian|seminar)\s+)*"
        rf"(?:(?:ta|tugas akhir)\s+)?(?:{DOMAIN_PATTERNS[domain]})"
        r"(?:\s+(?:ya|saja|aja|dong))?",
        reply,
        re.IGNORECASE,
    ):
        return None

    # Jika pengguna menjawab dengan tepat satu domain, sistem mengambil pertanyaan sebelumnya:
    pending = memory.get_last_question()
    # menggabungkan pertanyaan sebelumnya dengan domain yang baru diberikan.
    return f"{pending.rstrip(' ?.')} terkait {domain}?" if pending else None


# memecah satu pertanyaan yang mengandung beberapa kebutuhan informasi menjadi beberapa query pencarian
# Apa syarat KKP dan kapan jadwal pendaftaran KKP?
def decompose_query(query: str) -> tuple[str, ...]:
    """Pisahkan kebutuhan eksplisit tanpa memanggil LLM.

    Pemisahan hanya dilakukan ketika klausa berikutnya dimulai dengan kata
    tanya. Frasa seperti "dosen pembimbing dan penguji" tetap satu query.
    """
    # Belah kalimat di setiap pemisah klausa yang diikuti kata tanya.
    raw_clauses = _CLAUSE_SEPARATOR.split(query)
    # Jika potongan pertama hanya keterangan ("Untuk KKP") tanpa kata tanya, gabungkan dengan potongan kedua.
    if (
        len(raw_clauses) > 1
        and _CONTEXT_PREFIX.match(raw_clauses[0])
        and not re.search(rf"\b{_CLAUSE_START}", raw_clauses[0], re.IGNORECASE)
    ):
        # A leading qualifier is part of the question, not a search on its own.
        raw_clauses[:2] = [f"{raw_clauses[0]}, {raw_clauses[1]}"]
    # menghilangkan tanda baca di bagian tepi dan membuang klausa yang kurang dari dua kata
    clauses = [clause.strip(" ,;?.") for clause in raw_clauses]
    clauses = [clause for clause in clauses if len(clause.split()) >= 2]

    # Kurang dari dua klausa berarti tidak perlu dipecah: coba aturan khusus perbandingan,
    # lalu aturan nilai di transkrip; jika keduanya tidak cocok, pertanyaan dikembalikan apa adanya.
    if len(clauses) < 2:
        return _shared_comparison_queries(query) or _grade_posting_queries(query)

    # Lebih dari tiga klausa: klausa ketiga dan seterusnya digabung agar kueri maksimal tiga.
    if len(clauses) > MAX_SEARCH_QUERIES:
        clauses = [
            *clauses[: MAX_SEARCH_QUERIES - 1],
            " dan ".join(clauses[MAX_SEARCH_QUERIES - 1 :]),
        ]

    # Bila kalimat hanya menyebut satu panduan, tempelkan nama panduan ke klausa yang belum menyebutnya
    # agar tiap kueri tetap mencari di panduan yang benar. Klausa kembar dibuang.
    domain = _find_single_domain(query)
    queries: list[str] = []

    for clause in clauses:
        if domain and not _contains_domain(clause):
            clause = f"{clause} terkait {domain}"
        if clause not in queries:
            queries.append(clause)

    # Jika hanya tersisa satu kueri, kembalikan pertanyaan utuh.
    return tuple(queries) if len(queries) > 1 else (query,)


# menangani pertanyaan perbandingan antara dua domain.
# Bandingkan jumlah halaman proposal skripsi dan tugas akhir non skripsi.
# Jumlah halaman proposal untuk skripsi.
# Jumlah halaman proposal untuk tugas akhir non skripsi.
def _shared_comparison_queries(query: str) -> tuple[str, ...]:
    """Search both guides for a shared attribute such as a minimum page count."""
    domains = explicit_domains(query)
    # Hanya berlaku bila menyebut tepat dua panduan DAN ada kata perbandingan.
    if len(domains) != 2 or not _COMPARISON.search(query):
        return ()

    # Coba setiap kata penghubung sampai ditemukan pembagian kiri-kanan yang masing-masing
    # berisi satu panduan yang berbeda.
    for separator in _COMPARISON_SEPARATOR.finditer(query):
        left = query[:separator.start()]
        right = query[separator.end():].rstrip(" ?.")
        left_domains = explicit_domains(left)
        right_domains = explicit_domains(right)
        if len(left_domains) != 1 or len(right_domains) != 1 or left_domains == right_domains:
            continue

        left_domain, right_domain = left_domains[0], right_domains[0]
        # Buang nama panduan di ujung tiap bagian untuk mendapatkan topik bersama (mis. "jumlah halaman proposal").
        left_topic = _strip_trailing_domain(left, left_domain)
        right_topic = _strip_trailing_domain(right, right_domain)
        if left_topic == left or right_topic == right:
            continue
        if right_topic and not left_topic.casefold().endswith(right_topic.casefold()):
            continue

        # Buang kata "bandingkan" (dan "ketentuan") di depan topik.
        topic = re.sub(r"^bandingkan(?:\s+ketentuan)?\s+", "", left_topic, flags=re.I)
        if not topic:
            continue
        # Proposal length is documented in the seminar-proposal procedure.
        # This expands the search topic without changing the user's question.
        if _PAGE_COUNT.search(topic) and re.search(r"\bproposal$", topic, re.I):
            topic = re.sub(r"(?<!seminar )\bproposal$", "untuk seminar proposal", topic, flags=re.I)

        # Hasil: dua kueri dengan topik yang sama, satu untuk tiap panduan.
        return f"{topic} {left_domain}", f"{topic} {right_domain}"
    return ()


# Menghapus nama panduan (boleh diawali "TA"/"tugas akhir") di akhir teks.
def _strip_trailing_domain(text: str, domain: str) -> str:
    return re.sub(
        rf"(?:\b(?:ta|tugas akhir)\s+)?(?:{DOMAIN_PATTERNS[domain]})$",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()


# menangani pertanyaan tentang pencantuman nilai pada transkrip.
def _grade_posting_queries(query: str) -> tuple[str, ...]:
    """Focus retrieval on grade posting for a single guide and question."""
    # Harus ada kata transkrip, kata kemunculan nilai, dan kata "nilai"; jika tidak, kueri tidak diubah.
    if not (
        _TRANSCRIPT.search(query)
        and _GRADE_POSTING.search(query)
        and re.search(r"\bnilai(?:nya)?\b", query, re.IGNORECASE)
    ):
        return (query,)

    # Hanya untuk satu panduan; kuerinya difokuskan menjadi "pencantuman nilai <panduan> pada transkrip".
    domains = explicit_domains(query)
    if len(domains) != 1:
        return (query,)

    # The full request remains the reranking and generation question.
    return (f"pencantuman nilai {domains[0]} pada transkrip",)

# Mencari satu panduan yang disebut dalam pertanyaan; None bila tidak ada atau lebih dari satu.
def _find_single_domain(query: str) -> str | None:
    query_lower = query.lower()
    matched: list[str] = []

    for canonical, terms in _DOMAIN_TERMS:
        searchable = query_lower
        # Untuk Skripsi, istilah Non-Skripsi dihapus dulu agar "non skripsi" tidak ikut terhitung Skripsi.
        if canonical == "skripsi":
            non_skripsi_terms = _DOMAIN_TERMS[0][1]
            for term in non_skripsi_terms:
                searchable = searchable.replace(term, " ")
        if any(term in searchable for term in terms):
            matched.append(canonical)

    # Dianggap jelas hanya jika tepat satu panduan yang cocok.
    if len(matched) == 1:
        return matched[0]

    # Tidak ada nama panduan tetapi ada istilah jalur (wirausaha, karya ilmiah, ...) -> TA Non-Skripsi.
    if not matched and any(term in query_lower for term in _NON_SKRIPSI_TRACK_TERMS):
        return "tugas akhir non skripsi"

    return None


# Memeriksa apakah suatu kueri sudah mengandung sebutan panduan atau istilah jalur Non-Skripsi.
def _contains_domain(query: str) -> bool:
    query_lower = query.lower()
    return any(
        term in query_lower
        for _, terms in _DOMAIN_TERMS
        for term in terms
    ) or any(term in query_lower for term in _NON_SKRIPSI_TRACK_TERMS)
