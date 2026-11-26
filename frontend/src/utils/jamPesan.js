// Jam pesan untuk tooltip/hover: "17.16" (zona waktu peramban) dan nilai ISO untuk <time>.
// Tanggal kosong atau tidak valid mengembalikan null agar render pesan tidak pernah gagal.
export function jamPesan(createdAt) {
  if (createdAt === null || createdAt === undefined || createdAt === '') return null;
  const tanggal = new Date(createdAt);
  if (!Number.isFinite(tanggal.getTime())) return null;
  return {
    teks: tanggal.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' }),
    iso: tanggal.toISOString(),
  };
}
