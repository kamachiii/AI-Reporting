import { lazy, Suspense } from 'react';

// Recharts berat: grafik dimuat saat blok pertama yang memerlukannya tampil, bukan bersama bundel chat.
const GrafikBlok = lazy(() => import('./GrafikBlok'));

/** Grafik blok dengan tempat kosong setinggi grafik selama dimuat, supaya letak tabel tidak melompat. */
export default function GrafikMalas(props) {
  return (
    <Suspense fallback={<div className="h-56 w-full" aria-hidden="true" />}>
      <GrafikBlok {...props} />
    </Suspense>
  );
}
