import { api } from '../../../services/api';
import useResource from '../../../hooks/useResource';

const muatEngine = (signal) => api.getDbEngines(signal);

// Daftar engine database yang didukung server (bahan langkah pertama form koneksi).
export default function useDbEngine() {
  return useResource(muatEngine);
}
