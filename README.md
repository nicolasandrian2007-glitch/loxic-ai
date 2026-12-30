<div align="center">

<img src="frontend/public/favicon.svg" width="72" alt="">

# LOXIC.AI

**Bantu menulis skripsi, makalah, dan laporan dari dokumen Anda sendiri,<br>dengan bukti yang bisa dilihat di setiap kalimat bersumber.**

Gratis. AI-nya berjalan di komputer Anda, jadi dokumen Anda tidak perlu diunggah ke mana pun.

### [Unduh untuk Windows](https://github.com/nicolasandrian2007-glitch/loxic-ai/releases/latest)

[Fitur](#yang-bisa-dilakukan) · [Cara memasang](#cara-memasang) · [Mulai memakai](#mulai-memakai) · [Privasi](#privasi) · [Tanya jawab](#tanya-jawab) · [English](README.en.md)

</div>

![Draf Bab 2 di LOXIC.AI. Kalimat yang belum terbukti digarisbawahi merah, dan kutipan sumber dari kalimat yang diklik tampil di sampingnya.](docs/images/tulis.png)

Garis merah berarti kalimat itu belum terbukti. Klik kalimat mana pun untuk melihat kutipan aslinya.

## Yang bisa dilakukan

| Di aplikasi | Gunanya |
|---|---|
| **Dokumen** | Mencari isi PDF, Word, Excel, dan CSV Anda, serta merapikan folder yang berantakan |
| **Tanya** | Menjawab pertanyaan dari dokumen Anda, lengkap dengan kutipan aslinya |
| **Sumber** | Mencari jurnal dan memeriksa apakah sebuah referensi benar-benar ada |
| **Template** | Menyusun kerangka bab, juga dari file pedoman kampus Anda |
| **Tulis** | Membuat draf bab dari sumber yang Anda setujui, lalu menyimpannya sebagai Word (sitasi APA atau IEEE) |
| **Agent Office** | Mengerjakan satu perintah, misalnya "susun draf Bab 2", dari awal sampai akhir |

Cocok untuk skripsi, proposal penelitian, makalah, artikel ilmiah, laporan praktikum, dan laporan proyek.

<details>
<summary><b>Lihat tampilannya</b></summary>

**Tanya.** Setiap jawaban menunjukkan kalimat aslinya.

![Tab Tanya: jawaban dengan kutipan asli dan nama dokumennya](docs/images/tanya.png)

**Sumber.** Setujui atau tolak setiap jurnal yang ditemukan.

![Tab Sumber: tiga artikel jurnal dengan DOI yang sudah dicek dan tombol Setujui dan Tolak](docs/images/sumber.png)

**Agent Office.** Lihat apa yang dikerjakan setiap agen dan apa yang menunggu keputusan Anda.

![Agent Office: lima agen dengan tugasnya, dan dua hal yang menunggu keputusan pengguna](docs/images/agent-office.png)

</details>

## Cara memasang

Anda perlu Windows 10 atau 11 (64-bit) dan internet untuk mengunduh model AI sekitar 4 GB, sekali saja.

1. **Unduh aplikasinya.** Buka [halaman unduhan](https://github.com/nicolasandrian2007-glitch/loxic-ai/releases/latest), lalu pilih file yang berakhiran `setup.exe` di bagian **Assets**.
2. **Jalankan file itu.** Jika Windows memperingatkan bahwa penerbitnya tidak dikenal, klik **More info**, lalu **Run anyway**. Peringatan ini muncul karena aplikasi belum punya sertifikat berbayar.
3. **Pasang [Ollama](https://ollama.com/download)**, program gratis yang menjalankan AI di komputer Anda.
4. **Unduh AI-nya.** Di LOXIC.AI, buka **Model AI**, lalu klik **Unduh model AI**. Setelah muncul **Siap dipakai**, Anda bisa mulai.

## Mulai memakai

1. **Buat proyek.** Isi judul karya tulis Anda dan pilih jenisnya.
2. **Tambahkan folder.** Di tab **Dokumen**, klik **Tambah folder**, lalu **Baca dokumen**.
3. **Coba bertanya.** Di tab **Tanya**, tulis misalnya "Metode apa yang dipakai penelitian terdahulu?"
4. **Pilih sumber.** Di tab **Sumber**, cari jurnal dan setujui yang cocok. Lewati langkah ini jika dokumen Anda sudah cukup.
5. **Buat draf.** Di tab **Tulis**, pilih babnya dan susun drafnya. Periksa buktinya, tulis ulang dengan kata-kata Anda sendiri, lalu klik **Unduh Word**.

> [!IMPORTANT]
> AI bisa salah, juga pada kalimat yang tidak bergaris merah. Baca sumbernya sebelum mengutip, dan ikuti aturan kampus Anda tentang pemakaian AI.

## Privasi

- **Dokumen Anda tetap di komputer Anda.** Aplikasi hanya membaca folder yang Anda izinkan.
- **File tidak dipindahkan diam-diam.** Anda melihat usulannya dahulu, dan pemindahannya bisa dibatalkan.
- **Saat mencari jurnal, hanya kata kunci yang dikirim** ke Crossref, OpenAlex, dan DOAJ. Saat memeriksa referensi, yang dikirim adalah data referensi itu.
- **AI online mati sejak awal.** Jika Anda menyalakannya untuk sebuah proyek, sebagian isi dokumen proyek itu dikirim ke layanan yang Anda pilih.

## Tanya jawab

<details>
<summary><b>Apakah benar-benar gratis?</b></summary>

Ya. Aplikasi, Ollama, dan model AI-nya gratis, tanpa akun dan tanpa langganan.
</details>

<details>
<summary><b>Apakah bisa dipakai tanpa internet?</b></summary>

Bisa, setelah model AI selesai diunduh. Internet hanya diperlukan untuk mencari jurnal, memeriksa referensi, dan memakai AI online.
</details>

<details>
<summary><b>Apakah laptop saya cukup kuat?</b></summary>

Aplikasi ini baru diuji di satu komputer: Intel i5-11400F, RAM 16 GB, dan kartu grafis RX 6600. Di sana, jawaban dari artikel jurnal sungguhan muncul dalam sekitar 15 detik dan draf satu bab dalam sekitar 3 menit. Tanpa kartu grafis, prosesnya akan lebih lambat.

Jika terlalu lambat, Anda bisa memakai AI online dengan kunci gratis dari Groq, OpenRouter, atau Google Gemini. Baca dahulu bagian [Privasi](#privasi).
</details>

<details>
<summary><b>Apakah aplikasi ini menulis seluruh skripsi saya?</b></summary>

Tidak. Aplikasi ini hanya membuat draf untuk bagian yang bersandar pada pustaka. Metode, hasil, hipotesis, dan kesimpulan tetap Anda tulis sendiri karena berisi data dan keputusan Anda.
</details>

<details>
<summary><b>Mengapa PDF saya tidak terbaca?</b></summary>

Mungkin PDF itu hasil pindaian, jadi isinya berupa gambar. PDF seperti itu belum bisa dibaca, begitu juga file lama `.doc` dan `.xls`. Simpan ulang file lama sebagai `.docx` atau `.xlsx`.
</details>

<details>
<summary><b>Seberapa akurat hasilnya?</b></summary>

Dalam uji dengan sepuluh artikel jurnal Indonesia, 10 dari 11 jawaban benar. Contohnya masih sedikit dan belum diuji bersama mahasiswa. Hasil lengkapnya, termasuk yang belum tercapai, ada di [catatan pengukuran](docs/KPI.md) (bahasa Inggris).
</details>

## Butuh bantuan?

Menemukan masalah atau punya saran? [Tulis di sini](https://github.com/nicolasandrian2007-glitch/loxic-ai/issues/new) (perlu akun GitHub). Ceritakan apa yang Anda lakukan dan apa yang terjadi. Halaman itu terbuka untuk umum, jadi jangan sertakan isi dokumen pribadi atau kunci API.

## Untuk pengembang

[Panduan pengembang](docs/DEVELOPMENT.md) menjelaskan cara menjalankan kodenya dan susunan foldernya. Dibuat dengan Python (FastAPI), React, dan Tauri.
