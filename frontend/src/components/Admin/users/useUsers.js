import { api } from '../../../services/api';
import useResource from '../../../hooks/useResource';
import { requireList } from '../../../utils/resourceStore';

async function muatUsers(signal) {
  const [users, branches, roleResponse, companies] = await Promise.all([
    api.getUsers(signal),
    api.getBranches(signal),
    api.getRoles(signal).catch(() => null),
    api.getCompanies(signal),
  ]);
  return {
    users: requireList(users),
    branches: requireList(branches),
    roles: Array.isArray(roleResponse?.items) ? roleResponse.items : [],
    companies: requireList(companies),
  };
}

const AKSI = {
  buatUser: (payload) => api.createUser(payload),
  ubahUser: (id, payload) => api.updateUser(id, payload),
  ubahStatusUser: (id, aktif) => api.setUserStatus(id, aktif),
  hapusUser: (id) => api.deleteUser(id),
};

// Data halaman Pengguna (user, cabang, peran, perusahaan) beserta aksi tulisnya.
export default function useUsers() {
  const resource = useResource(muatUsers);
  return { ...resource, ...AKSI };
}
