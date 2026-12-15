import { Fragment } from 'react';
import { segmenJeda } from '../../../utils/teksAdmin';

// Pengenal teknis yang hanya boleh patah di _ . - : /, bukan di tengah kata.
export default function TeksJeda({ teks, className = '', title }) {
  return (
    <span className={`wrap-break-word ${className}`} title={title ?? teks}>
      {segmenJeda(teks).map((bagian, i) => <Fragment key={i}>{i > 0 && <wbr />}{bagian}</Fragment>)}
    </span>
  );
}
