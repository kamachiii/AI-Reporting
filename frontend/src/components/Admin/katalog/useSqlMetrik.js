import { useCallback, useState } from 'react';

import { api } from '../../../services/api';
import { pesanGalatApi } from '../../../utils/katalogData';

// Pratinjau SQL satu metrik, dimuat saat diminta. `sql` null = belum dimuat; selain itu { sql } atau { galat }.
export default function useSqlMetrik(metrikId) {
  const [sql, setSql] = useState(null);
  const muat = useCallback(async () => {
    try {
      const d = await api.getKatalogMetrikDetail(metrikId);
      setSql(d.galat ? { galat: d.galat } : { sql: d.sql });
    } catch (error) {
      setSql({ galat: pesanGalatApi(error, 'SQL pratinjau gagal dimuat.') });
    }
  }, [metrikId]);
  return { sql, muat };
}
