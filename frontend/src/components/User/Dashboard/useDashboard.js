import { useEffect, useState } from 'react';
import { api } from '../../../services/api';

export function useOpsiCabang(branchCode) {
  const [opsiCabang, setOpsiCabang] = useState([]);

  useEffect(() => {
    if (!branchCode) return undefined;
    let batal = false;
    api.getDashboardCabang(branchCode)
      .then((res) => {
        if (!batal) setOpsiCabang(Array.isArray(res?.cabang) ? res.cabang : []);
      })
      .catch(() => {
        if (!batal) setOpsiCabang([]);
      });
    return () => {
      batal = true;
    };
  }, [branchCode]);

  return opsiCabang;
}
