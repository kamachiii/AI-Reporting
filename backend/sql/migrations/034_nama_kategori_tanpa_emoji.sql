-- 034: Nama kategori tanpa emoji.
--
-- Nama tampilan kategori dipakai di panel admin dan di konteks AI, jadi harus
-- teks biasa. Emoji hanya ada di sub-kategori kolom sensitif hasil impor
-- pemetaan awal. Idempoten: UPDATE berdasarkan kode, aman dijalankan ulang.

UPDATE kategori SET nama = 'Harga Pokok, HPP & Harga Beli'
 WHERE kode = 'kol/hpp';
UPDATE kategori SET nama = 'Diskon, Potongan & Harga Khusus'
 WHERE kode = 'kol/diskon';
UPDATE kategori SET nama = 'Komisi, Insentif, Bonus & Target'
 WHERE kode = 'kol/komisi';
UPDATE kategori SET nama = 'Gaji, THR & Payroll'
 WHERE kode = 'kol/payroll';
UPDATE kategori SET nama = 'Margin, Profit & Upping Price'
 WHERE kode = 'kol/margin';
UPDATE kategori SET nama = 'PPh & Potongan Pajak'
 WHERE kode = 'kol/pajak';
UPDATE kategori SET nama = 'Identitas (KTP, NIK, NPWP, Data Keluarga)'
 WHERE kode = 'kol/identitas';
UPDATE kategori SET nama = 'Kontak, Alamat & Email'
 WHERE kode = 'kol/kontak';
UPDATE kategori SET nama = 'Rekening, Bank & Kartu'
 WHERE kode = 'kol/bank';
UPDATE kategori SET nama = 'Kredensial & API (password/token)'
 WHERE kode = 'kol/kredensial';
UPDATE kategori SET nama = 'Batas Kredit Pelanggan'
 WHERE kode = 'kol/limit';