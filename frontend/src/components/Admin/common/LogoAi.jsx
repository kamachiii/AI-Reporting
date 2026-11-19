import { useMemo, useState } from 'react';
import { Sparkles } from 'lucide-react';

import { cariLogo } from '../../../utils/logoAi';

// Logo vendor AI untuk kartu model. Gambarnya SVG statis yang dibundel Vite,
// jadi tidak ada permintaan jaringan saat modal dibuka.
//
// Bila vendor tidak dikenali (model buatan sendiri) atau gambarnya gagal
// dimuat, kartu memakai ikon AI umum — bukan huruf provider — supaya tidak ada
// label "9R"/"CU" yang tidak berarti apa-apa bagi pengguna.
const BERKAS = import.meta.glob('../../../assets/logo-ai/*.svg', {
  eager: true, query: '?url', import: 'default',
});

const SUMBER = Object.fromEntries(Object.entries(BERKAS).map(([jalur, url]) => {
  const slug = jalur.split('/').pop().replace(/\.svg$/, '');
  return [slug, url];
}));

export default function LogoAi({ provider, model, size = 28, className = '' }) {
  const [gagal, setGagal] = useState(false);
  const logo = useMemo(() => cariLogo(provider, model), [provider, model]);
  const src = logo ? SUMBER[logo.slug] : null;

  if (!src || gagal) {
    return (
      <span className={`inline-flex items-center justify-center text-muted ${className}`} aria-hidden="true">
        <Sparkles size={Math.round(size * 0.82)} />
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