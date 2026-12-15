import { useState } from 'react';
import {
  formAwalUser, galatValidasiUser, hapusPenugasan, peranBisaDipilih, peranSamaAwal, samakanRole, susunPayloadUser,
  tambahPenugasan, toggleKode, ubahJadiAdmin, ubahPenugasan,
} from '../../../utils/userForm';

// Isian modal pengguna: form, penugasan role per perusahaan, validasi, dan payload simpan.
// Isian di-reset saat `user` berganti (penyesuaian saat render, bukan di effect).
// Props: user (null = tambah), roles, companies, onSave(payload).
export default function useFormUser({ user, roles, companies, onSave }) {
  const isEditMode = !!user;
  const [prevUser, setPrevUser] = useState(user);
  const [form, setForm] = useState(() => formAwalUser(user));
  const [showPass, setShowPass] = useState(false);
  const [confirmError, setConfirmError] = useState('');
  const [allCompanyRole, setAllCompanyRole] = useState(peranSamaAwal(user));

  if (prevUser !== user) {
    setPrevUser(user);
    setForm(formAwalUser(user));
    setShowPass(false);
    setConfirmError('');
    setAllCompanyRole(peranSamaAwal(user));
  }

  const activeCompanies = companies.filter(company => company.is_active);
  const selectableRoles = peranBisaDipilih(roles, user);

  const addCompanyRole = () => {
    const daftar = tambahPenugasan(form.company_roles, activeCompanies);
    if (!daftar) return;
    const baru = daftar[daftar.length - 1];
    setForm(prev => ({ ...prev, company_roles: [...prev.company_roles, baru] }));
  };
  const setCompanyRole = (index, patch) => {
    setForm(prev => ({ ...prev, company_roles: ubahPenugasan(prev.company_roles, index, patch) }));
  };
  const toggleCompanyBranch = (index, code) => {
    const assignment = form.company_roles[index];
    setCompanyRole(index, { branch_codes: toggleKode(assignment.branch_codes || [], code) });
  };
  const removeCompanyRole = (index) => {
    setForm(prev => ({ ...prev, company_roles: hapusPenugasan(prev.company_roles, index) }));
  };
  const setSameRoleForAll = (role) => {
    setForm(prev => ({ ...prev, company_roles: samakanRole(prev.company_roles, activeCompanies, role) }));
  };
  const toggleBranch = (code) => {
    setForm((prev) => ({ ...prev, branch_codes: toggleKode(prev.branch_codes, code) }));
  };
  const setAdmin = (checked) => setForm(prev => ubahJadiAdmin(prev, checked));
  const setField = (field, value) => setForm(prev => ({ ...prev, [field]: value }));
  // Dari mode lama ke mode role per perusahaan.
  const pakaiRolePerPerusahaan = () => setForm(prev => ({ ...prev, company_roles_configured: true, role: 'user', branch_codes: [], company_roles: [] }));

  const handleSubmit = (e) => {
    e.preventDefault();
    const galat = galatValidasiUser(form, isEditMode);
    if (galat) {
      setConfirmError(galat);
      return;
    }
    setConfirmError('');
    onSave(susunPayloadUser(form, isEditMode));
  };

  return {
    isEditMode, form, showPass, setShowPass, confirmError, allCompanyRole, setAllCompanyRole,
    activeCompanies, selectableRoles, addCompanyRole, setCompanyRole, toggleCompanyBranch, removeCompanyRole,
    setSameRoleForAll, toggleBranch, setAdmin, setField, pakaiRolePerPerusahaan, handleSubmit,
  };
}
