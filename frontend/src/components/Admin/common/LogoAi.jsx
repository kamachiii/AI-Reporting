import { useMemo, useState } from 'react';

import { cariLogo } from '../../../utils/logoAi';
import { inisial } from '../../../utils/pemilihData';

// Logo vendor AI untuk kartu model. Gambarnya SVG statis yang dibundel Vite,
// jadi tidak ada permintaan jaringan saat modal dibuka.
//
// Bila vendor tidak dikenali (router generik, model buatan sendiri) atau
// gambarnya gagal dimuat, komponen ini mengembalikan dua huruf awal provider —
// tampilan lama yang sudah dikenal — supaya kartu tidak pernah kosong.
const BERKAS = import.meta.glob('../../../assets/logo-ai/*.svg', {
  eager: true, query: '?url', import: 'default',
});

const SUMBER = Object.fromEntries(Object.entries(BERKAS).map(([jalur, url]) => {
  const slug = jalur.split('/').pop().replace(/\.svg$/, '');
  return [slug, url];
}));

export default function LogoAi({ provider, model, nama, size = 28, className = '' }) {
  const [gagal, setGagal] = useState(false);
  const logo = useMemo(() => cariLogo(provider, model), [provider, model]);
  const src = logo ? SUMBER[logo.slug] : null;

  if (!src || gagal) {
    return (
      <span className={`text-xs font-bold ${className}`} aria-hidden="true">
        {inisial({ label: nama || provider || '' })}
      </span>
    );
  }

  return (
    <img
      src={src}
      alt={logo.label}
      width={size}
      height={size}
      loading="lazy"
      className={`object-contain ${className}`}
      onError={() => setGagal(true)}
    />
  );
}