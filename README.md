<div align="center">

<img src="frontend/public/favicon.svg" width="72" alt="">

# LOXIC.AI

**Bantu kamu nulis skripsi, makalah, dan laporan dari dokumenmu sendiri.<br>Tiap kalimat yang pakai sumber bisa dicek buktinya.**

Gratis. AI-nya jalan di komputermu sendiri, jadi dokumenmu nggak perlu di-upload ke mana-mana.

### [Download untuk Windows](https://github.com/nicolasandrian2007-glitch/loxic-ai/releases/latest)

[Bisa apa aja](#bisa-apa-aja) · [Cara install](#cara-install) · [Mulai pakai](#mulai-pakai) · [Privasi](#privasi) · [Tanya jawab](#tanya-jawab) · [English](README.en.md)

</div>

![Draf Bab 2 di LOXIC.AI. Kalimat yang belum terbukti digarisbawahi merah, dan kutipan sumber dari kalimat yang diklik muncul di sampingnya.](docs/images/tulis.png)

Garis merah artinya kalimat itu belum terbukti. Klik kalimatnya buat lihat kutipan asli dari sumbernya.

## Bisa apa aja

| Menu | Buat apa |
|---|---|
| **Dokumen** | Cari isi file PDF, Word, Excel, dan CSV kamu, plus beresin folder yang berantakan |
| **Tanya** | Tanya apa aja soal isi dokumenmu, jawabannya lengkap dengan kutipan asli |
| **Sumber** | Cari jurnal dan cek apakah sebuah referensi beneran ada |
| **Template** | Bikin kerangka bab, bisa juga dari file pedoman kampusmu |
| **Tulis** | Bikin draf bab dari sumber yang kamu setujui, lalu simpan ke Word (sitasi APA atau IEEE) |
| **Agent Office** | Kasih satu perintah, misalnya "susun draf Bab 2", nanti AI yang bagi-bagi tugasnya |

Bisa dipakai buat skripsi, proposal penelitian, makalah, artikel ilmiah, laporan praktikum, dan laporan proyek.

<details>
<summary><b>Lihat tampilannya</b></summary>

**Tanya.** Kalimat aslinya bisa langsung kamu lihat di bawah jawaban.

![Menu Tanya: jawaban dengan kutipan asli dan nama dokumennya](docs/images/tanya.png)

**Sumber.** Kamu yang pilih jurnal mana yang dipakai dan mana yang nggak.

![Menu Sumber: tiga artikel jurnal dengan DOI yang sudah dicek dan tombol Setujui dan Tolak](docs/images/sumber.png)

**Agent Office.** Kelihatan siapa lagi ngerjain apa, dan apa yang masih nunggu keputusanmu.

![Agent Office: lima agen dengan tugasnya, dan dua hal yang menunggu keputusan pengguna](docs/images/agent-office.png)

</details>

## Cara install

Kamu butuh Windows 10 atau 11 (64-bit) dan internet buat download model AI sekitar 4 GB. Cukup sekali aja.

1. **Download aplikasinya.** Buka [halaman download](https://github.com/nicolasandrian2007-glitch/loxic-ai/releases/latest), terus pilih file yang akhirannya `setup.exe` di bagian **Assets**.
2. **Buka filenya.** Kalau Windows bilang penerbitnya nggak dikenal, klik **More info**, lalu **Run anyway**. Peringatan ini muncul karena aplikasinya belum punya sertifikat, dan sertifikat itu berbayar.
3. **Install [Ollama](https://ollama.com/download)**, program gratis yang menjalankan AI di komputermu.
4. **Download AI-nya.** Di LOXIC.AI, buka **Model AI**, lalu klik **Unduh model AI**. Kalau sudah muncul **Siap dipakai**, berarti beres.

## Mulai pakai

1. **Bikin proyek.** Isi judul tulisanmu, pilih jenisnya, lalu klik **Buat proyek**.
2. **Masukin folder.** Di menu **Dokumen**, klik **Tambah folder**, lalu **Baca dokumen**.
3. **Coba tanya.** Di menu **Tanya**, ketik misalnya "Metode apa yang dipakai penelitian terdahulu?"
4. **Pilih sumber.** Di menu **Sumber**, cari jurnal, lalu klik **Setujui** di yang cocok. Kalau dokumenmu sudah cukup, lewati aja.
5. **Bikin draf.** Di menu **Tulis**, pilih babnya, lalu klik **Susun draf**. Cek buktinya, tulis ulang pakai kata-katamu sendiri, lalu klik **Unduh Word**.

> [!IMPORTANT]
> AI bisa salah, termasuk di kalimat yang nggak ada garis merahnya. Baca dulu sumbernya sebelum kamu kutip, dan ikuti aturan kampusmu soal pemakaian AI.

## Privasi

- **Dokumenmu tetap di komputermu.** Aplikasi ini cuma baca folder yang kamu izinkan.
- **File nggak bakal dipindah diam-diam.** Kamu lihat dulu usulannya, dan kalau berubah pikiran bisa dibatalkan.
- **Waktu cari jurnal, yang dikirim cuma kata kuncinya** ke Crossref, OpenAlex, dan DOAJ. Waktu cek referensi, yang dikirim cuma data referensi itu.
- **AI online mati dari awal.** Kalau kamu nyalain buat sebuah proyek, sebagian isi dokumen proyek itu dikirim ke layanan yang kamu pilih.

## Tanya jawab

<details>
<summary><b>Beneran gratis?</b></summary>

Iya. Aplikasinya, Ollama, dan model AI-nya gratis. Nggak perlu bikin akun atau langganan.
</details>

<details>
<summary><b>Bisa dipakai tanpa internet?</b></summary>

Bisa, setelah model AI-nya selesai di-download. Internet cuma perlu buat cari jurnal, cek referensi, dan pakai AI online.
</details>

<details>
<summary><b>Laptopku kuat nggak?</b></summary>

Jujur, aplikasi ini baru dites di satu komputer: Intel i5-11400F, RAM 16 GB, dan kartu grafis RX 6600. Di situ, jawaban dari artikel jurnal asli muncul sekitar 15 detik dan draf satu bab jadi sekitar 3 menit. Tanpa kartu grafis, pasti lebih lambat.

Kalau kelamaan, kamu bisa pakai AI online dengan kunci API gratis dari Groq, OpenRouter, atau Google Gemini. Baca dulu bagian [Privasi](#privasi), ya.
</details>

<details>
<summary><b>Bisa nulis seluruh skripsiku?</b></summary>

Nggak. Aplikasi ini cuma bikin draf buat bagian yang isinya dari pustaka. Metode, hasil, hipotesis, dan kesimpulan tetap kamu tulis sendiri, karena itu data dan keputusanmu.
</details>

<details>
<summary><b>Kenapa PDF-ku nggak kebaca?</b></summary>

Mungkin PDF-nya hasil scan, jadi isinya gambar. Yang begitu belum bisa dibaca, sama kayak file lama `.doc` dan `.xls`. Kalau filenya format lama, simpan ulang jadi `.docx` atau `.xlsx`.
</details>

<details>
<summary><b>Seberapa akurat?</b></summary>

Waktu dites pakai sepuluh artikel jurnal Indonesia, 10 dari 11 jawabannya benar. Tapi tesnya masih kecil dan belum dicoba bareng mahasiswa. Hasil lengkapnya, termasuk target yang belum tercapai, ada di [catatan pengukuran](docs/KPI.md) (bahasa Inggris).
</details>

## Butuh bantuan?

Ada yang error atau punya saran? [Tulis di sini](https://github.com/nicolasandrian2007-glitch/loxic-ai/issues/new) (perlu akun GitHub). Ceritain aja kamu lagi ngapain dan apa yang terjadi. Semua orang bisa baca halaman itu, jadi jangan masukin isi dokumen pribadi atau kunci API.

## Buat developer

Mau jalanin atau ngubah kodenya? Baca [panduan developer](docs/DEVELOPMENT.md) (bahasa Inggris). Dibuat pakai Python (FastAPI), React, dan Tauri.
