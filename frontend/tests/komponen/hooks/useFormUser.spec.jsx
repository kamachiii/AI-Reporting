import { describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import useFormUser from '../../../src/components/Admin/users/useFormUser';

const ROLES = [
  { role: 'sales_manager', label: 'Sales Manager' },
  { role: 'admin', label: 'Admin' },
  { role: 'bengkel', label: 'Bengkel', requires_source_mapping: true, mapped_source_count: 0 },
];
const COMPANIES = [
  { code: 'A', name: 'PT A', is_active: true },
  { code: 'B', name: 'PT B', is_active: true },
  { code: 'C', name: 'PT C', is_active: false },
];
const submit = () => ({ preventDefault: vi.fn() });
const pasang = (user = null, onSave = vi.fn()) => ({
  onSave,
  ...renderHook((p) => useFormUser({ user: p.user, roles: ROLES, companies: COMPANIES, onSave }), { initialProps: { user } }),
});

describe('tambah pengguna', () => {
  it('mulai dari mode role per perusahaan, hanya perusahaan aktif yang bisa ditugaskan', () => {
    const { result } = pasang();
    expect(result.current.isEditMode).toBe(false);
    expect(result.current.form.company_roles_configured).toBe(true);
    expect(result.current.activeCompanies.map(c => c.code)).toEqual(['A', 'B']);
    expect(result.current.selectableRoles.map(r => r.role)).toEqual(['user', 'sales_manager']);
  });

  it('validasi menahan simpan: username, password, lalu minimal satu penugasan', () => {
    const { result, onSave } = pasang();
    act(() => result.current.handleSubmit(submit()));
    expect(result.current.confirmError).toBe('Username minimal 3 karakter.');
    act(() => result.current.setField('username', 'budi'));
    act(() => result.current.handleSubmit(submit()));
    expect(result.current.confirmError).toBe('Password minimal 8 karakter.');
    act(() => result.current.setField('password', 'rahasia123'));
    act(() => result.current.handleSubmit(submit()));
    expect(result.current.confirmError).toMatch(/minimal satu perusahaan/);
    expect(onSave).not.toHaveBeenCalled();
  });

  it('penugasan: tambah mengambil perusahaan aktif yang belum dipakai, berhenti saat habis', () => {
    const { result } = pasang();
    act(() => result.current.addCompanyRole());
    act(() => result.current.addCompanyRole());
    act(() => result.current.addCompanyRole());
    expect(result.current.form.company_roles.map(a => a.company_code)).toEqual(['A', 'B']);
  });

  it('ubah role, pilih cabang (bisa dibatalkan), dan hapus penugasan', () => {
    const { result } = pasang();
    act(() => result.current.addCompanyRole());
    act(() => result.current.setCompanyRole(0, { role: 'sales_manager' }));
    act(() => result.current.toggleCompanyBranch(0, 'JKT'));
    act(() => result.current.toggleCompanyBranch(0, 'BDG'));
    act(() => result.current.toggleCompanyBranch(0, 'JKT'));
    expect(result.current.form.company_roles[0]).toEqual({ company_code: 'A', role: 'sales_manager', branch_codes: ['BDG'] });
    act(() => result.current.removeCompanyRole(0));
    expect(result.current.form.company_roles).toEqual([]);
  });

  it('role sama untuk semua perusahaan aktif mempertahankan cabang yang sudah dipilih', () => {
    const { result } = pasang();
    act(() => result.current.addCompanyRole());
    act(() => result.current.toggleCompanyBranch(0, 'JKT'));
    act(() => result.current.setSameRoleForAll('sales_manager'));
    expect(result.current.form.company_roles).toEqual([
      { company_code: 'A', role: 'sales_manager', branch_codes: ['JKT'] },
      { company_code: 'B', role: 'sales_manager', branch_codes: [] },
    ]);
  });

  it('simpan yang sah mengirim payload bersih tanpa cabang mode lama', () => {
    const { result, onSave } = pasang();
    act(() => result.current.setField('username', '  budi  '));
    act(() => result.current.setField('password', 'rahasia123'));
    act(() => result.current.setField('email', '  '));
    act(() => result.current.addCompanyRole());
    act(() => result.current.handleSubmit(submit()));
    expect(result.current.confirmError).toBe('');
    expect(onSave).toHaveBeenCalledWith({
      username: 'budi', email: null, role: 'user', branch_codes: [],
      company_roles: [{ company_code: 'A', role: 'user', branch_codes: [] }], password: 'rahasia123',
    });
  });
});

describe('mode admin dan mode lama', () => {
  it('menjadikan admin melepas penugasan dan cabang; mencabutnya kembali ke role user per perusahaan', () => {
    const { result } = pasang();
    act(() => result.current.addCompanyRole());
    act(() => result.current.setAdmin(true));
    expect(result.current.form).toMatchObject({ role: 'admin', company_roles_configured: false, company_roles: [], branch_codes: [] });
    act(() => result.current.setAdmin(false));
    expect(result.current.form).toMatchObject({ role: 'user', company_roles_configured: true });
  });

  it('pakaiRolePerPerusahaan memindahkan akun mode lama ke mode baru dengan isian bersih', () => {
    const lama = { username: 'lama', role: 'sales_manager', branches: ['JKT'], company_roles_configured: false };
    const { result } = pasang(lama);
    expect(result.current.form.company_roles_configured).toBe(false);
    act(() => result.current.pakaiRolePerPerusahaan());
    expect(result.current.form).toMatchObject({ company_roles_configured: true, role: 'user', branch_codes: [], company_roles: [] });
  });

  it('toggleBranch mengatur cabang pada mode lama', () => {
    const { result } = pasang({ username: 'lama', role: 'user', branches: [], company_roles_configured: false });
    act(() => result.current.toggleBranch('JKT'));
    expect(result.current.form.branch_codes).toEqual(['JKT']);
  });
});

describe('ubah pengguna', () => {
  const user = { username: 'budi', email: 'b@x.id', role: 'user', company_roles_configured: true, company_roles: [{ company_code: 'A', role: 'sales_manager', branch_codes: [] }] };

  it('isian terisi dari pengguna, password boleh kosong dan tidak ikut dikirim', () => {
    const { result, onSave } = pasang(user);
    expect(result.current.isEditMode).toBe(true);
    expect(result.current.allCompanyRole).toBe('sales_manager');
    act(() => result.current.handleSubmit(submit()));
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(onSave.mock.calls[0][0]).not.toHaveProperty('password');
  });

  it('role yang butuh pemetaan sumber tetap bisa dipilih bila itu role pengguna sendiri', () => {
    const { result } = pasang({ ...user, role: 'bengkel' });
    expect(result.current.selectableRoles.map(r => r.role)).toContain('bengkel');
  });

  it('isian direset saat pengguna yang dibuka berganti, termasuk galat dan tampil password', () => {
    const { result, rerender } = pasang(user);
    act(() => result.current.setField('username', 'diubah'));
    act(() => result.current.setShowPass(true));
    act(() => result.current.setField('company_roles', []));
    act(() => result.current.handleSubmit(submit()));
    expect(result.current.confirmError).not.toBe('');
    rerender({ user: { ...user, username: 'ani' } });
    expect(result.current.form.username).toBe('ani');
    expect(result.current.showPass).toBe(false);
    expect(result.current.confirmError).toBe('');
  });
});
