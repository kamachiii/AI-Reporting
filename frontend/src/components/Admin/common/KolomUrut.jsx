import SortableHeader from './SortableHeader';
import SortIcon from './SortIcon';

// Judul kolom yang bisa diurutkan. `lebar` berisi kelas ukuran (w-24, min-w-[180px]); `urutan` dan `onUrut`
// berasal dari useDaftarTabel.
export default function KolomUrut({ kunci, urutan, onUrut, lebar = '', padding = 'p-3', children }) {
  return (
    <SortableHeader className={`${padding} ${lebar} cursor-pointer select-none hover:text-ink`} onClick={() => onUrut(kunci)} columnKey={kunci} sortConfig={urutan}>
      {children} <SortIcon columnKey={kunci} sortConfig={urutan} />
    </SortableHeader>
  );
}
