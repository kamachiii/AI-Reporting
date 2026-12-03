// State pencarian, urutan, dan halaman tabel hasil. Tetap di induk (bukan di TabelHasil) supaya beralih
// grafik/tabel tidak mereset pencarian atau urutan (review 4.4).
import { useMemo, useState } from 'react';
import { periodLabelForRow, isYearColumn, periodSortKey } from '../../../utils/periodLabels';
import { compareExactNumbers } from '../../../utils/exactNumbers';

export function useTabelHasil(activeRows, activeColumns) {
  const [tableSearch, setTableSearch] = useState('');
  const [sortCol, setSortCol] = useState(null);
  const [sortDir, setSortDir] = useState('asc');
  const [tablePage, setTablePage] = useState(1);
  // 25 baris per halaman: tabel hasil yang umum (daftar bulan, peringkat, ringkasan)
  // tampil utuh tanpa paginasi, seperti jawaban chatbot. Hasil lebih besar tetap
  // terbagi halaman dan dapat disaring.
  const [pageSize, setPageSize] = useState(25);

  const handleSort = (col) => {
    if (sortCol === col) {
      if (sortDir === 'asc') {
        setSortDir('desc');
      } else {
        setSortCol(null);
        setSortDir('asc');
      }
    } else {
      setSortCol(col);
      setSortDir('asc');
    }
    setTablePage(1);
  };

  const filteredRows = useMemo(() => {
    if (!tableSearch.trim()) return activeRows;
    const q = tableSearch.toLowerCase().trim();
    return activeRows.filter((row) => {
      const values = Array.isArray(row) ? row : activeColumns.map((column) => row?.[column]);
      return values.some((val, index) => {
        if (val === null || val === undefined) return false;
        return String(val).toLowerCase().includes(q)
          || String(periodLabelForRow(activeColumns, row, index) ?? '').toLowerCase().includes(q);
      });
    });
  }, [activeRows, activeColumns, tableSearch]);

  const sortedRows = useMemo(() => {
    if (!sortCol) return filteredRows;
    const colIdx = activeColumns.indexOf(sortCol);
    return [...filteredRows].sort((a, b) => {
      const valA = Array.isArray(a) ? a[colIdx] : a[sortCol];
      const valB = Array.isArray(b) ? b[colIdx] : b[sortCol];

      if (valA === null || valA === undefined) return 1;
      if (valB === null || valB === undefined) return -1;

      const yearIndex = activeColumns.findIndex(isYearColumn);
      const yearA = yearIndex < 0 ? null : (Array.isArray(a) ? a[yearIndex] : a[activeColumns[yearIndex]]);
      const yearB = yearIndex < 0 ? null : (Array.isArray(b) ? b[yearIndex] : b[activeColumns[yearIndex]]);
      const periodA = periodSortKey(valA, sortCol, yearA);
      const periodB = periodSortKey(valB, sortCol, yearB);
      if (periodA !== null && periodB !== null) {
        return sortDir === 'asc' ? periodA - periodB : periodB - periodA;
      }

      const exactOrder = compareExactNumbers(valA, valB);
      if (exactOrder !== null) return sortDir === 'asc' ? exactOrder : -exactOrder;
      const numA = Number(valA);
      const numB = Number(valB);
      if (!Number.isNaN(numA) && !Number.isNaN(numB)) {
        return sortDir === 'asc' ? numA - numB : numB - numA;
      }

      const strA = String(valA).toLowerCase();
      const strB = String(valB).toLowerCase();
      return sortDir === 'asc' ? strA.localeCompare(strB) : strB.localeCompare(strA);
    });
  }, [filteredRows, sortCol, sortDir, activeColumns]);

  const totalPages = pageSize === 'all' ? 1 : Math.max(1, Math.ceil(sortedRows.length / pageSize));
  const paginatedRows = useMemo(() => {
    if (pageSize === 'all') return sortedRows;
    const start = (tablePage - 1) * pageSize;
    return sortedRows.slice(start, start + pageSize);
  }, [sortedRows, tablePage, pageSize]);

  return { tableSearch, setTableSearch, sortCol, sortDir, tablePage, setTablePage, pageSize, setPageSize, handleSort, filteredRows, sortedRows, totalPages, paginatedRows };
}
