const satuDesimal = new Intl.NumberFormat('id-ID', {
  minimumFractionDigits: 0,
  maximumFractionDigits: 1,
});

/** Format durasi API berunit milidetik menjadi detik/menit untuk dibaca manusia. */
export function formatDurationMs(value) {
  if (value === null || value === undefined || value === '') return null;
  const milliseconds = Number(value);
  if (!Number.isFinite(milliseconds) || milliseconds < 0) return null;

  const totalPersepuluhDetik = Math.round(milliseconds / 100);
  if (totalPersepuluhDetik < 600) {
    if (totalPersepuluhDetik === 0) {
      return milliseconds === 0 ? '0 detik' : '< 0,1 detik';
    }
    return `${satuDesimal.format(totalPersepuluhDetik / 10)} detik`;
  }

  const menit = Math.floor(totalPersepuluhDetik / 600);
  const sisaPersepuluhDetik = totalPersepuluhDetik % 600;
  if (sisaPersepuluhDetik === 0) return `${menit} menit`;
  const sisaDetik = satuDesimal.format(sisaPersepuluhDetik / 10);
  return `${menit} menit ${sisaDetik} detik`;
}
