// Logika murni formulir pengguna (UserModal): isian awal, daftar role yang boleh dipilih, penugasan role per
// perusahaan, validasi, dan payload simpan. Tanpa React.

// Isian awal / isian setelah `user` berganti. user kosong = tambah pengguna baru (mode role per perusahaan).
export function formAwalUser(user) {
  return {
    username: user?.username || '',
    email: user?.email || '',
    password: '',
    role: user?.role || 'user',
    branch_codes: user?.branches || [],
    company_roles: user?.company_roles || [],
    company_roles_configured: user ? !!user.company_roles_configured : true,
  };
}

// Role bawaan pilihan "role yang sama untuk semua perusahaan".
export function peranSamaAwal(user) {
  return user?.company_roles?.[0]?.role || 'user';
}

function roleBolehDipilih(item, user) {
  return !item.requires_source_mapping || item.mapped_source_count > 0 || item.role === user?.role;
}

// Role untuk penugasan per perusahaan: 'user' bebas dulu, lalu role dari server selain admin tanpa duplikat.
export function peranBisaDipilih(roles, user) {
  return [
    { role: 'user', label: 'User, tanpa pembatasan tabel/kolom', allowed_branches_mode: 'own' },
    ...roles.filter(item => item.role !== 'admin' && roleBolehDipilih(item, user)),
  ].filter((item, index, all) => all.findIndex(entry => entry.role === item.role) === index);
}

// Role untuk mode lama (satu role bagi seluruh akun).
export function peranModeLama(roles, user) {
  return [{ role: 'user', label: 'User' }, ...roles.filter(item => roleBolehDipilih(item, user))];
}

export function toggleKode(daftar, kode) {
  return daftar.includes(kode) ? daftar.filter((c) => c !== kode) : [...daftar, kode];
}

// Menambah penugasan untuk perusahaan aktif pertama yang belum ditugaskan; mengembalikan daftar baru
// atau null bila semuanya sudah ditugaskan.
export function tambahPenugasan(companyRoles, perusahaanAktif) {
  const assigned = new Set(companyRoles.map(item => item.company_code));
  const company = perusahaanAktif.find(item => !assigned.has(item.code));
  if (!company) return null;
  return [...companyRoles, { company_code: company.code, role: 'user', branch_codes: [] }];
}

export function ubahPenugasan(companyRoles, index, patch) {
  return companyRoles.map((assignment, itemIndex) => (itemIndex === index ? { ...assignment, ...patch } : assignment));
}

export function hapusPenugasan(companyRoles, index) {
  return companyRoles.filter((_, itemIndex) => itemIndex !== index);
}

// Role yang sama untuk semua perusahaan aktif; cabang yang sudah dipilih dipertahankan.
export function samakanRole(companyRoles, perusahaanAktif, role) {
  return perusahaanAktif.map(company => {
    const current = companyRoles.find(item => item.company_code === company.code);
    return { company_code: company.code, role, branch_codes: current?.branch_codes || [] };
  });
}

// Kode perusahaan yang dipakai penugasan LAIN (bukan indeks ini).
export function perusahaanDipakaiLain(companyRoles, index) {
  return new Set(companyRoles.filter((_, itemIndex) => itemIndex !== index).map(item => item.company_code));
}

// Pilihan pemilih perusahaan satu penugasan: perusahaannya sendiri dulu, lalu yang belum dipakai penugasan lain.
export function pilihanPerusahaanPenugasan(company, perusahaanAktif, dipakaiLain, kodeSaatIni) {
  return [
    ...(company ? [{ value: company.code, label: company.name, hint: company.code }] : []),
    ...perusahaanAktif
      .filter(item => !dipakaiLain.has(item.code) && item.code !== kodeSaatIni)
      .map(item => ({ value: item.code, label: item.name, hint: item.code })),
  ];
}

export function cabangPerusahaan(branches, companyCode) {
  return branches.filter(branch => branch.company_code === companyCode && branch.is_active && branch.company_active);
}

export function cabangAktifSemua(branches) {
  return branches.filter(branch => branch.is_active && branch.company_active);
}

// Tombol admin: administrator sistem tidak punya role perusahaan atau cabang.
export function ubahJadiAdmin(prev, checked) {
  return {
    ...prev,
    role: checked ? 'admin' : 'user',
    company_roles_configured: !checked,
    company_roles: checked ? [] : prev.company_roles,
    branch_codes: [],
  };
}

// Pesan galat validasi sebelum simpan, atau '' bila isian sah.
export function galatValidasiUser(form, isEditMode) {
  if (!isEditMode && form.username.trim().length < 3) return 'Username minimal 3 karakter.';
  if (!isEditMode && form.password.length < 8) return 'Password minimal 8 karakter.';
  if (form.company_roles_configured && form.company_roles.length === 0) {
    return 'Tambahkan minimal satu perusahaan dan role untuk akun ini.';
  }
  return '';
}

export function susunPayloadUser(form, isEditMode) {
  const payload = {
    username: form.username.trim(),
    email: form.email.trim() || null,
    // Company-scoped assignments use a neutral legacy role; admin remains system-only.
    role: form.company_roles_configured ? 'user' : form.role,
    branch_codes: form.company_roles_configured ? [] : (form.role === 'admin' ? [] : form.branch_codes),
    company_roles: form.company_roles_configured ? form.company_roles : undefined,
  };
  if (!isEditMode || form.password) payload.password = form.password;
  return payload;
}

// True bila isian belum memungkinkan akun disimpan (belum ada penugasan, atau mode lama tanpa cabang sama sekali).
export function belumBisaDisimpan(form, branches) {
  return form.company_roles_configured ? form.company_roles.length === 0 : form.role !== 'admin' && branches.length === 0;
}
