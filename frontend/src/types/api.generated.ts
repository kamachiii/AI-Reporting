// BERKAS HASIL GENERATE: jangan diubah tangan. Buat ulang dengan `npm run tipe:api` (lihat scripts/buat-tipe-api.mjs).
export interface paths {
    "/auth/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Login */
        post: operations["login_auth_login_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Logout
         * @description Hapus cookie sesi browser. Publik: tanpa sesi sah pun cookie basi tetap perlu dibersihkan.
         *
         *     Token yang sudah terbit tetap sah sampai kedaluwarsa bila disalin di luar browser; pencabutan semua sesi
         *     tetap lewat ganti password/nonaktifkan akun (token_version, review 1.15).
         */
        post: operations["logout_auth_logout_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Me
         * @description Keadaan akun sekarang, dibaca ulang dari DB.
         *
         *     Dipakai frontend saat memuat panel supaya menu mengikuti hak yang berlaku
         *     hari ini, bukan hak saat login. Menolak (401) bila akun sudah nonaktif,
         *     sehingga sesi lama tidak terus menghidupkan panel admin.
         */
        get: operations["me_auth_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/companies": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Companies */
        get: operations["get_companies_admin_companies_get"];
        put?: never;
        /** Create Company */
        post: operations["create_company_admin_companies_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/companies/{code}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Update Company
         * @description Update company metadata and its parent access gate only.
         *
         *     Branch status is independent and is never changed by this operation.
         */
        put: operations["update_company_admin_companies__code__put"];
        post?: never;
        /**
         * Delete Company
         * @description Hapus perusahaan + seluruh cabangnya secara transaksional.
         *     Menolak jika masih ada tenant terpasang pada cabang manapun.
         */
        delete: operations["delete_company_admin_companies__code__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/branches": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Branches */
        get: operations["get_branches_admin_branches_get"];
        put?: never;
        /** Create Branch */
        post: operations["create_branch_admin_branches_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/branches/{code}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Update Branch */
        put: operations["update_branch_admin_branches__code__put"];
        post?: never;
        /** Delete Branch */
        delete: operations["delete_branch_admin_branches__code__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/branches/{code}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Set Branch Status
         * @description Aktifkan/nonaktifkan satu cabang tanpa menyentuh data lainnya.
         */
        put: operations["set_branch_status_admin_branches__code__status_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/branches-with-tenants": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Branches With Tenants
         * @description Branch + metadata tenant (tanpa password) — dipakai TargetPicker scope tenant.
         */
        get: operations["get_branches_with_tenants_admin_branches_with_tenants_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/users": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Users
         * @description Daftar semua user + cabang yang di-assign.
         */
        get: operations["get_users_admin_users_get"];
        put?: never;
        /** Create User */
        post: operations["create_user_admin_users_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/users/{user_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Update User */
        put: operations["update_user_admin_users__user_id__put"];
        post?: never;
        /**
         * Delete User
         * @description Hapus user permanen.
         *     Guards: bukan diri sendiri, bukan admin terakhir yang aktif.
         */
        delete: operations["delete_user_admin_users__user_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/users/{user_id}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Set User Status
         * @description Aktifkan/nonaktifkan user (lebih aman daripada hapus permanen).
         */
        put: operations["set_user_status_admin_users__user_id__status_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/db-engines": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Db Engines */
        get: operations["get_db_engines_admin_db_engines_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/db-connections": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Db Connections
         * @description Daftar semua database terdaftar (tanpa password).
         */
        get: operations["get_db_connections_admin_db_connections_get"];
        put?: never;
        /**
         * Create Db Connection
         * @description Daftarkan database baru ke registry (password dienkripsi Fernet).
         */
        post: operations["create_db_connection_admin_db_connections_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/db-connections/{conn_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Update Db Connection
         * @description Update entri registry. Password kosong = tidak diubah.
         */
        put: operations["update_db_connection_admin_db_connections__conn_id__put"];
        post?: never;
        /**
         * Delete Db Connection
         * @description Hapus entri registry. Ditolak jika masih ada cabang yang memakainya.
         */
        delete: operations["delete_db_connection_admin_db_connections__conn_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/db-connections/{conn_id}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Set Db Connection Status
         * @description Toggle registry availability without probing or removing mappings.
         */
        put: operations["set_db_connection_status_admin_db_connections__conn_id__status_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/db-connections/{conn_id}/test-connection": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Test Db Connection
         * @description Tes koneksi nyata ke database yang terdaftar (dekripsi password).
         */
        post: operations["test_db_connection_admin_db_connections__conn_id__test_connection_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/db-connections/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Status Semua Koneksi
         * @description Status koneksi untuk kebutuhan tampilan (tanpa jejak audit).
         */
        get: operations["status_semua_koneksi_admin_db_connections_status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/db-connections/test-all": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Test All Db Connections
         * @description Sama dengan GET /db-connections/status, dipertahankan untuk klien lama.
         */
        post: operations["test_all_db_connections_admin_db_connections_test_all_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Tenants
         * @description Daftar tenant untuk admin. Password tidak pernah dikirim; username
         *     database disertakan sebagai metadata koneksi untuk detail cabang.
         */
        get: operations["get_tenants_admin_tenants_get"];
        put?: never;
        /**
         * Create Tenant
         * @description Hubungkan cabang ke database registry (pilih dari dropdown).
         */
        post: operations["create_tenant_admin_tenants_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants/{branch_code}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Update Tenant
         * @description Ganti database yang ditunjuk cabang.
         */
        put: operations["update_tenant_admin_tenants__branch_code__put"];
        post?: never;
        /**
         * Delete Tenant
         * @description Putuskan koneksi database dari cabang.
         *
         *     Baris tenant TIDAK dihapus: KB, kuota, dan langganan cabang tetap tersimpan dan pulih saat cabang
         *     disambungkan lagi. Hapus permanen lewat DELETE /tenants/{kode}/permanen (admin root).
         */
        delete: operations["delete_tenant_admin_tenants__branch_code__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants/{branch_code}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Set Tenant Status
         * @description Enable/disable a tenant mapping without removing the mapping.
         */
        put: operations["set_tenant_status_admin_tenants__branch_code__status_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants/{branch_code}/zona-waktu": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Set Tenant Zona Waktu
         * @description Zona waktu data cabang: dasar frasa relatif seperti "tahun ini" dan "bulan lalu" (Fase 1.4).
         */
        put: operations["set_tenant_zona_waktu_admin_tenants__branch_code__zona_waktu_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants/{branch_code}/permanen": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Delete Tenant Permanen
         * @description Hapus permanen tenant yang sudah diputus. Khusus admin root.
         *
         *     Isi baris (KB, kuota, langganan) dikembalikan di respons sebagai ekspor terakhir sebelum dihapus.
         *     Transaksi kunci-hapus-audit wajib ada di `tenant_admin_data.hapus_permanen`.
         */
        delete: operations["delete_tenant_permanen_admin_tenants__branch_code__permanen_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants/{branch_code}/test-connection": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Test Tenant Connection */
        post: operations["test_tenant_connection_admin_tenants__branch_code__test_connection_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants/{branch_code}/refresh-schema": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Refresh Tenant Schema */
        post: operations["refresh_tenant_schema_admin_tenants__branch_code__refresh_schema_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants/{branch_code}/knowledge-base": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Knowledge Base
         * @description KB saat ini milik tenant (atau struktur kosong bila belum diisi) + metadata.
         */
        get: operations["get_knowledge_base_admin_tenants__branch_code__knowledge_base_get"];
        /**
         * Put Knowledge Base
         * @description Simpan KB tenant: validate -> UPDATE parameterized -> kembalikan hasil.
         */
        put: operations["put_knowledge_base_admin_tenants__branch_code__knowledge_base_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants/{branch_code}/knowledge-base/validate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Validate Knowledge Base
         * @description Dry-run validasi KB: TIDAK menyimpan apa pun, TIDAK menyentuh DB tenant.
         *
         *     Dipakai tombol 'Validasi' di form admin; juga berguna untuk pemeriksaan
         *     massal via API. Return {ok, errors, peringatan} — errors kosong berarti valid; peringatan (istilah yang
         *     bentrok dengan metrik katalog disahkan) tidak menghalangi penyimpanan. Hanya membaca core DB.
         */
        post: operations["validate_knowledge_base_admin_tenants__branch_code__knowledge_base_validate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/global-kb/sync": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Sync Global Kb
         * @description Trigger sinkronisasi KB global dari registry skema.
         *
         *     Proses: fetch semua items (paginated) → upsert ke tabel
         *     global_knowledge_base → hapus orphan → kembalikan statistik.
         *     Idempoten: menjalankan berkali-kali aman.
         */
        post: operations["sync_global_kb_admin_global_kb_sync_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/global-kb/stats": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Global Kb Stats
         * @description Statistik KB global (total items, per kind).
         */
        get: operations["global_kb_stats_admin_global_kb_stats_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/global-kb/items": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Global Kb Items
         * @description List items KB global dengan pagination & filter opsional.
         */
        get: operations["list_global_kb_items_admin_global_kb_items_get"];
        put?: never;
        /**
         * Create Global Kb Item
         * @description Buat item KB global baru secara manual.
         */
        post: operations["create_global_kb_item_admin_global_kb_items_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/global-kb/items/{item_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Global Kb Item
         * @description Ambil detail satu item KB global berdasarkan ID.
         */
        get: operations["get_global_kb_item_admin_global_kb_items__item_id__get"];
        /**
         * Update Global Kb Item
         * @description Update item KB global existing.
         */
        put: operations["update_global_kb_item_admin_global_kb_items__item_id__put"];
        post?: never;
        /**
         * Delete Global Kb Item
         * @description Hapus item KB global berdasarkan ID.
         */
        delete: operations["delete_global_kb_item_admin_global_kb_items__item_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants/{branch_code}/eval-cases": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Eval Cases
         * @description Daftar pertanyaan emas (golden set) milik tenant cabang ini.
         */
        get: operations["get_eval_cases_admin_tenants__branch_code__eval_cases_get"];
        put?: never;
        /**
         * Create Eval Case
         * @description Tambah pertanyaan emas. sql_harapan diverifikasi dulu terhadap skema
         *     efektif — verifier menolak = 422 (golden set yang salah tidak masuk).
         */
        post: operations["create_eval_case_admin_tenants__branch_code__eval_cases_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants/{branch_code}/eval-cases/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Pratinjau Sql Harapan
         * @description Pratinjau hasil SQL acuan sebelum disimpan sebagai kasus uji.
         *
         *     SQL melewati verifier yang sama dengan penyimpanan kasus (default-deny, skema efektif),
         *     lalu dijalankan baca-saja di database cabang dengan batas waktu dan batas baris yang sama
         *     dengan pembanding evaluasi: paling banyak 20 baris pertama, yaitu yang benar-benar
         *     dibandingkan saat run. Tidak ada yang disimpan.
         */
        post: operations["pratinjau_sql_harapan_admin_tenants__branch_code__eval_cases_preview_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants/{branch_code}/eval-cases/{case_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Update Eval Case
         * @description Edit pertanyaan emas (field yang dikirim saja yang berubah).
         */
        put: operations["update_eval_case_admin_tenants__branch_code__eval_cases__case_id__put"];
        post?: never;
        /**
         * Delete Eval Case
         * @description Hapus pertanyaan emas dari golden set.
         */
        delete: operations["delete_eval_case_admin_tenants__branch_code__eval_cases__case_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants/{branch_code}/eval-run": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Run Eval
         * @description Mulai run golden set lewat Vanna sebagai pengguna chat yang dipilih.
         *
         *     Validasi (tenant, langganan AI, penguji) tetap sinkron. Kasus dijalankan di latar dan disimpan satu per
         *     satu; status dan kemajuan dibaca lewat GET eval-runs/{run_id}. Run kedua di cabang yang sama -> 409.
         */
        post: operations["run_eval_admin_tenants__branch_code__eval_run_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants/{branch_code}/eval-runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Eval Runs
         * @description Riwayat evaluasi; run tanpa engine tercatat berasal dari runner legacy.
         */
        get: operations["get_eval_runs_admin_tenants__branch_code__eval_runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants/{branch_code}/eval-runs/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Eval Run Detail
         * @description Rincian satu run: ringkasan dan hasil tiap kasus (tanpa SQL yang dihasilkan AI).
         */
        get: operations["get_eval_run_detail_admin_tenants__branch_code__eval_runs__run_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/ai-configs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Ai Configs */
        get: operations["get_ai_configs_admin_ai_configs_get"];
        put?: never;
        /** Create Ai Config */
        post: operations["create_ai_config_admin_ai_configs_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/ai-configs/{config_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Update Ai Config */
        put: operations["update_ai_config_admin_ai_configs__config_id__put"];
        post?: never;
        /** Delete Ai Config */
        delete: operations["delete_ai_config_admin_ai_configs__config_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/ai-configs/{config_id}/test": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Test Ai Config */
        post: operations["test_ai_config_admin_ai_configs__config_id__test_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/ai-providers/models": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Fetch Models From Provider */
        post: operations["fetch_models_from_provider_admin_ai_providers_models_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/ai-configs/test-draft": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Test Ai Config Draft */
        post: operations["test_ai_config_draft_admin_ai_configs_test_draft_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/ai-configs/test-all": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Test All Ai Configs
         * @description Tes koneksi SEMUA config AI secara paralel.
         *     Return: { "<config_id>": {status, message}, ... }
         */
        post: operations["test_all_ai_configs_admin_ai_configs_test_all_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/audit-logs/llm": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Audit Logs Llm */
        get: operations["get_audit_logs_llm_admin_audit_logs_llm_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/audit-logs/sql": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Audit Logs Sql */
        get: operations["get_audit_logs_sql_admin_audit_logs_sql_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/audit-logs/admin": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Audit Logs Admin */
        get: operations["get_audit_logs_admin_admin_audit_logs_admin_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/audit-logs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Audit Logs */
        get: operations["get_audit_logs_admin_audit_logs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/audit-logs/options": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Audit Log Options */
        get: operations["audit_log_options_admin_audit_logs_options_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/audit-logs/{audit_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Audit Log Detail */
        get: operations["audit_log_detail_admin_audit_logs__audit_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/errors/summary": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Incident Summary */
        get: operations["incident_summary_admin_errors_summary_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/errors": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Incidents */
        get: operations["list_incidents_admin_errors_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/errors/{incident_id}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Update Incident Status */
        patch: operations["update_incident_status_admin_errors__incident_id__status_patch"];
        trace?: never;
    };
    "/admin/ai-metrics/dashboard": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Dashboard */
        get: operations["get_dashboard_admin_ai_metrics_dashboard_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/ai-quotas": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Ai Quotas */
        get: operations["list_ai_quotas_admin_ai_quotas_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/ai-quotas/{branch_code}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Update Ai Quota */
        patch: operations["update_ai_quota_admin_ai_quotas__branch_code__patch"];
        trace?: never;
    };
    "/admin/ai-quotas/{branch_code}/reset": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reset Ai Quota */
        post: operations["reset_ai_quota_admin_ai_quotas__branch_code__reset_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/roles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Roles
         * @description Daftar role yang memiliki konfigurasi izin.
         */
        get: operations["list_roles_admin_roles_get"];
        put?: never;
        /**
         * Create Role
         * @description Buat role baru dalam keadaan belum dapat dipakai untuk chat.
         */
        post: operations["create_role_admin_roles_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/roles/sources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Role Sources
         * @description List active data sources with the saved schema catalog, never credentials.
         */
        get: operations["list_role_sources_admin_roles_sources_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/roles/{role}/sources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Role Source Mappings */
        get: operations["list_role_source_mappings_admin_roles__role__sources_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/roles/{role}/sources/{db_connection_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Role Source */
        get: operations["get_role_source_admin_roles__role__sources__db_connection_id__get"];
        /** Update Role Source */
        put: operations["update_role_source_admin_roles__role__sources__db_connection_id__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/roles/{role}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Update Role
         * @description Ubah izin role terdaftar (berlaku untuk chat berikutnya).
         */
        put: operations["update_role_admin_roles__role__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/roles/{role}/cakupan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Role Cakupan
         * @description Cakupan cabang dan kolom yang selalu ditutup untuk satu role.
         */
        get: operations["get_role_cakupan_admin_roles__role__cakupan_get"];
        /**
         * Update Role Cakupan
         * @description Ubah cakupan cabang dan kolom terlarang tanpa menyentuh akses tabel.
         */
        put: operations["update_role_cakupan_admin_roles__role__cakupan_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/kategori": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Daftar Kategori
         * @description Pohon kategori (kedalaman bebas) + jumlah objek terpetakan per node.
         */
        get: operations["daftar_kategori_admin_kategori_get"];
        put?: never;
        /** Buat Kategori */
        post: operations["buat_kategori_admin_kategori_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/kategori/{kategori_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Ubah Kategori */
        put: operations["ubah_kategori_admin_kategori__kategori_id__put"];
        post?: never;
        /** Hapus Kategori */
        delete: operations["hapus_kategori_admin_kategori__kategori_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/kategori/sumber": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Daftar Sumber
         * @description Sumber data aktif: mode izin + ringkasan pemetaan (tanpa kredensial).
         */
        get: operations["daftar_sumber_admin_kategori_sumber_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/kategori/sumber/{db_connection_id}/ringkasan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Ringkasan Sumber */
        get: operations["ringkasan_sumber_admin_kategori_sumber__db_connection_id__ringkasan_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/kategori/sumber/{db_connection_id}/katalog": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Katalog Objek
         * @description Katalog objek sumber + status pemetaan (termasuk yang belum dipetakan).
         */
        get: operations["katalog_objek_admin_kategori_sumber__db_connection_id__katalog_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/kategori/sumber/{db_connection_id}/objek": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Cari Objek */
        get: operations["cari_objek_admin_kategori_sumber__db_connection_id__objek_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/kategori/sumber/{db_connection_id}/pemetaan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Petakan Objek */
        post: operations["petakan_objek_admin_kategori_sumber__db_connection_id__pemetaan_post"];
        /** Lepas Pemetaan */
        delete: operations["lepas_pemetaan_admin_kategori_sumber__db_connection_id__pemetaan_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/kategori/sumber/{db_connection_id}/pratinjau-aktivasi": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Pratinjau Aktivasi
         * @description Dampak aktivasi mode kategori per role (tanpa mengubah apa pun).
         *
         *     `branch_code` opsional: karena cabang boleh mencabut kategori, angka
         *     tingkat perusahaan tidak berlaku untuk cabang yang mencabut.
         */
        get: operations["pratinjau_aktivasi_admin_kategori_sumber__db_connection_id__pratinjau_aktivasi_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/kategori/sumber/{db_connection_id}/mode": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Ubah Mode */
        put: operations["ubah_mode_admin_kategori_sumber__db_connection_id__mode_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/sumber/{db_connection_id}/dataset": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Daftar Dataset */
        get: operations["daftar_dataset_admin_katalog_sumber__db_connection_id__dataset_get"];
        put?: never;
        /** Buat Dataset */
        post: operations["buat_dataset_admin_katalog_sumber__db_connection_id__dataset_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/sumber/{db_connection_id}/dataset/periksa": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Periksa Dataset
         * @description Validasi tanpa menyimpan; mengembalikan kolom dataset dan SQL tersusun.
         */
        post: operations["periksa_dataset_admin_katalog_sumber__db_connection_id__dataset_periksa_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/dataset/{dataset_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Detail Dataset */
        get: operations["detail_dataset_admin_katalog_dataset__dataset_id__get"];
        /** Ubah Dataset */
        put: operations["ubah_dataset_admin_katalog_dataset__dataset_id__put"];
        post?: never;
        /** Hapus Dataset */
        delete: operations["hapus_dataset_admin_katalog_dataset__dataset_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/dataset/{dataset_id}/metrik": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Buat Metrik */
        post: operations["buat_metrik_admin_katalog_dataset__dataset_id__metrik_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/metrik/{metrik_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Detail Metrik */
        get: operations["detail_metrik_admin_katalog_metrik__metrik_id__get"];
        /** Ubah Metrik */
        put: operations["ubah_metrik_admin_katalog_metrik__metrik_id__put"];
        post?: never;
        /** Hapus Metrik */
        delete: operations["hapus_metrik_admin_katalog_metrik__metrik_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/metrik/{metrik_id}/sahkan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Sahkan Metrik */
        post: operations["sahkan_metrik_admin_katalog_metrik__metrik_id__sahkan_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/metrik/{metrik_id}/cabut": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Cabut Pengesahan */
        post: operations["cabut_pengesahan_admin_katalog_metrik__metrik_id__cabut_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/{entitas}/{entitas_id}/riwayat": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Riwayat */
        get: operations["riwayat_admin_katalog__entitas___entitas_id__riwayat_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/sumber/{db_connection_id}/tabel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Objek Tabel
         * @description Kolom satu tabel/view beserta deskripsinya (untuk formulir admin).
         */
        get: operations["objek_tabel_admin_katalog_sumber__db_connection_id__tabel_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/sumber/{db_connection_id}/deskripsi": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Daftar Deskripsi */
        get: operations["daftar_deskripsi_admin_katalog_sumber__db_connection_id__deskripsi_get"];
        /** Simpan Deskripsi */
        put: operations["simpan_deskripsi_admin_katalog_sumber__db_connection_id__deskripsi_put"];
        post?: never;
        /** Hapus Deskripsi */
        delete: operations["hapus_deskripsi_admin_katalog_sumber__db_connection_id__deskripsi_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/sumber/{db_connection_id}/salin": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Salin Katalog
         * @description Templat katalog: salin deskripsi, dataset, dan metrik dari sumber lain ke sumber ini.
         *
         *     Tanpa `terapkan` hanya pratinjau validasi terhadap skema sumber ini. Butir yang sudah ada tidak ditimpa;
         *     metrik masuk sebagai draf.
         */
        post: operations["salin_katalog_admin_katalog_sumber__db_connection_id__salin_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/sumber/{db_connection_id}/profil/kandidat": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Kandidat Profil
         * @description Tabel ber-kolom tanggal dan nominal/flag dari snapshot skema; tidak menyentuh database tenant.
         */
        get: operations["kandidat_profil_admin_katalog_sumber__db_connection_id__profil_kandidat_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/sumber/{db_connection_id}/profil": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Daftar Profil
         * @description Profil tersimpan; `basi` menandai tabel yang kolomnya sudah berubah sejak diprofil.
         */
        get: operations["daftar_profil_admin_katalog_sumber__db_connection_id__profil_get"];
        put?: never;
        /**
         * Jalankan Profil
         * @description Jalankan profil baca-saja untuk tabel terpilih. Setiap SQL lewat verifier keamanan; penolakan dicatat.
         */
        post: operations["jalankan_profil_admin_katalog_sumber__db_connection_id__profil_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/sumber/{db_connection_id}/usulan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Usulan Definisi
         * @description Usulan dataset per domain dari snapshot skema dan profil tersimpan; tidak menyentuh database tenant.
         */
        get: operations["usulan_definisi_admin_katalog_sumber__db_connection_id__usulan_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/sumber/{db_connection_id}/usulan/dampak": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Dampak Usulan
         * @description Angka per tahun dengan/tanpa filter dan baris contoh untuk satu pilihan definisi (baca-saja, lewat verifier).
         */
        post: operations["dampak_usulan_admin_katalog_sumber__db_connection_id__usulan_dampak_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/sumber/{db_connection_id}/usulan/konfirmasi": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Konfirmasi Usulan
         * @description Simpan pilihan admin sebagai dataset beserta metrik dasar berstatus draf.
         */
        post: operations["konfirmasi_usulan_admin_katalog_sumber__db_connection_id__usulan_konfirmasi_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/dataset/{dataset_id}/uji-silang": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Daftar Uji Silang */
        get: operations["daftar_uji_silang_admin_katalog_dataset__dataset_id__uji_silang_get"];
        put?: never;
        /**
         * Simpan Uji Silang
         * @description Hitung angka dataset untuk tahun itu (baca-saja, lewat verifier) dan simpan bersama angka laporan resmi.
         */
        post: operations["simpan_uji_silang_admin_katalog_dataset__dataset_id__uji_silang_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/dataset/{dataset_id}/uji-silang/{tahun}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Hapus Uji Silang */
        delete: operations["hapus_uji_silang_admin_katalog_dataset__dataset_id__uji_silang__tahun__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/sumber/{db_connection_id}/relasi": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Daftar Relasi */
        get: operations["daftar_relasi_admin_katalog_sumber__db_connection_id__relasi_get"];
        put?: never;
        /** Simpan Relasi */
        post: operations["simpan_relasi_admin_katalog_sumber__db_connection_id__relasi_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/sumber/{db_connection_id}/relasi/usulan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Usulan Relasi
         * @description Usulan relasi dari foreign key dan nama kolom kunci; tidak menyentuh database tenant.
         */
        get: operations["usulan_relasi_admin_katalog_sumber__db_connection_id__relasi_usulan_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/sumber/{db_connection_id}/relasi/bukti": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Bukti Relasi
         * @description Hitung keunikan kunci tujuan dan baris asal yang cocok (baca-saja, lewat verifier).
         */
        post: operations["bukti_relasi_admin_katalog_sumber__db_connection_id__relasi_bukti_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/relasi/{relasi_id}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Status Relasi */
        post: operations["status_relasi_admin_katalog_relasi__relasi_id__status_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/relasi/{relasi_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Hapus Relasi */
        delete: operations["hapus_relasi_admin_katalog_relasi__relasi_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/sumber/{db_connection_id}/kesiapan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Kesiapan Sumber
         * @description Hitung ulang status Siap/Sebagian/Belum keempat domain beserta alasannya, dan saklar wajib tiap tenant.
         */
        get: operations["kesiapan_sumber_admin_katalog_sumber__db_connection_id__kesiapan_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/sumber/{db_connection_id}/kesiapan/wajib": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Kesiapan Wajib
         * @description Aktifkan atau matikan penolakan pertanyaan domain Belum untuk satu tenant sumber ini.
         */
        put: operations["kesiapan_wajib_admin_katalog_sumber__db_connection_id__kesiapan_wajib_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/katalog/dataset/{dataset_id}/sidik-tipe/terima": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Terima Sidik Tipe
         * @description Terima tipe kolom saat ini sebagai acuan setelah admin memeriksa dampak perubahan skema.
         */
        post: operations["terima_sidik_tipe_admin_katalog_dataset__dataset_id__sidik_tipe_terima_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/platform-admins": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Daftar Platform Admin */
        get: operations["daftar_platform_admin_admin_platform_admins_get"];
        put?: never;
        /** Angkat Platform Admin */
        post: operations["angkat_platform_admin_admin_platform_admins_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/platform-admins/{user_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Cabut Platform Admin */
        delete: operations["cabut_platform_admin_admin_platform_admins__user_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/company-admins": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Daftar Company Admin */
        get: operations["daftar_company_admin_admin_company_admins_get"];
        put?: never;
        /** Angkat Company Admin */
        post: operations["angkat_company_admin_admin_company_admins_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/company-admins/{user_id}/{company_code}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Cabut Company Admin */
        delete: operations["cabut_company_admin_admin_company_admins__user_id___company_code__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/perusahaan/ringkasan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Ringkasan
         * @description Perusahaan yang dikelola + statistik ringkas (tanpa detail objek).
         */
        get: operations["ringkasan_admin_perusahaan_ringkasan_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/perusahaan/katalog-kategori": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Katalog Kategori
         * @description Nama kategori (pohon) untuk dipilih saat menyusun role.
         *
         *     Tidak memuat daftar objek/tabel/kolom — sesuai keputusan domain.
         */
        get: operations["katalog_kategori_admin_perusahaan_katalog_kategori_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/perusahaan/cabang": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Daftar Cabang
         * @description Cabang yang boleh diatur admin ini (bukan seluruh cabang perusahaan).
         */
        get: operations["daftar_cabang_admin_perusahaan_cabang_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/perusahaan/pengguna": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Daftar Pengguna
         * @description Pengguna yang punya role di perusahaan ini, disaring ke wilayah admin.
         */
        get: operations["daftar_pengguna_admin_perusahaan_pengguna_get"];
        put?: never;
        /**
         * Buat Pengguna
         * @description Buat akun baru langsung dengan role perusahaan dan wilayah cabangnya.
         */
        post: operations["buat_pengguna_admin_perusahaan_pengguna_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/perusahaan/roles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Daftar Role */
        get: operations["daftar_role_admin_perusahaan_roles_get"];
        put?: never;
        /** Buat Role */
        post: operations["buat_role_admin_perusahaan_roles_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/perusahaan/roles/{role}/kategori": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Lihat Grant Role */
        get: operations["lihat_grant_role_admin_perusahaan_roles__role__kategori_get"];
        /** Atur Grant Role */
        put: operations["atur_grant_role_admin_perusahaan_roles__role__kategori_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/perusahaan/pengguna/{user_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Ubah Pengguna
         * @description Ubah email, password, role, atau wilayah cabang akun di perusahaannya.
         */
        put: operations["ubah_pengguna_admin_perusahaan_pengguna__user_id__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/perusahaan/pengguna/{user_id}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Status Pengguna
         * @description Aktifkan/nonaktifkan akun. Pengganti hapus permanen untuk admin perusahaan.
         */
        put: operations["status_pengguna_admin_perusahaan_pengguna__user_id__status_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/perusahaan/glosarium": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lihat Glosarium
         * @description Glosarium yang berlaku untuk semua cabang perusahaan ini.
         *
         *     Dibaca terpisah dari glosarium cabang supaya admin melihat lapisan mana yang
         *     ia ubah; urutan menang tetap global < perusahaan < cabang.
         */
        get: operations["lihat_glosarium_admin_perusahaan_glosarium_get"];
        /**
         * Simpan Glosarium Perusahaan
         * @description Ganti seluruh glosarium perusahaan; validasinya sama dengan KB cabang.
         */
        put: operations["simpan_glosarium_perusahaan_admin_perusahaan_glosarium_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/runtime-config": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Chat Runtime Config
         * @description Public timing contract for the authenticated chat client, no secrets.
         */
        get: operations["chat_runtime_config_chat_runtime_config_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/branches": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Chat Branches
         * @description Cabang (dan sumber database-nya) yang boleh dipakai akun ini untuk chat.
         *
         *     Daftar dihitung ulang oleh guard chat dari DB, bukan dari token, sehingga
         *     akun dengan beberapa perusahaan/database melihat seluruh cakupannya yang
         *     berlaku hari ini. Kredensial dan host koneksi tidak pernah dikirim.
         */
        get: operations["chat_branches_chat_branches_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/query": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Chat Query */
        post: operations["chat_query_chat_query_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/conversations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Conversations
         * @description Daftar seluruh sesi percakapan user pada satu cabang (terbaru -> terlama).
         */
        get: operations["list_conversations_chat_conversations_get"];
        put?: never;
        post?: never;
        /**
         * Delete All Conversations
         * @description Hapus seluruh riwayat percakapan user di satu cabang.
         */
        delete: operations["delete_all_conversations_chat_conversations_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/conversations/{conversation_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Conversation Messages
         * @description Ambil pesan spesifik dari satu sesi percakapan.
         */
        get: operations["get_conversation_messages_chat_conversations__conversation_id__get"];
        put?: never;
        post?: never;
        /**
         * Delete Conversation
         * @description Hapus satu sesi percakapan beserta seluruh pesannya.
         */
        delete: operations["delete_conversation_chat_conversations__conversation_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/history": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Chat History
         * @description 50 pesan terakhir percakapan user pada satu cabang (lama -> baru).
         */
        get: operations["chat_history_chat_history_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/explain": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Chat Explain */
        post: operations["chat_explain_chat_explain_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/export-excel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Chat Export Excel
         * @description Ekspor hasil kueri ke file spreadsheet Excel (.xlsx) dengan format akuntansi dan chart native.
         */
        post: operations["chat_export_excel_chat_export_excel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/query-stream": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Chat Query Stream
         * @description Varian streaming SSE dari /chat/query (UX: napas progresif).
         *
         *     Event: {"jenis":"status",...} adaptif jalur, {"jenis":"tab",...} per
         *     tab selesai, {"jenis":"selesai","jawaban":{...}} di akhir,
         *     {"jenis":"galat","status":<http>, "detail":...} bila gagal.
         *     Guard 403/409/429 keluar SEBELUM stream (status HTTP normal).
         *     Semua request menggunakan Agent Vanna; field mode lama dari klien diabaikan.
         */
        post: operations["chat_query_stream_chat_query_stream_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/usage": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Usage */
        get: operations["get_usage_chat_usage_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/layanan-ai": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Layanan Ai
         * @description Apakah layanan AI cabang ini sedang bermasalah (untuk banner di chat).
         */
        get: operations["layanan_ai_chat_layanan_ai_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/templates": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Templates */
        get: operations["list_templates_chat_templates_get"];
        put?: never;
        /** Create Template */
        post: operations["create_template_chat_templates_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/templates/{template_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Update Template */
        put: operations["update_template_chat_templates__template_id__put"];
        post?: never;
        /** Delete Template */
        delete: operations["delete_template_chat_templates__template_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/templates/{template_id}/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Preview Template */
        post: operations["preview_template_chat_templates__template_id__preview_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/templates/{template_id}/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Run */
        post: operations["create_run_chat_templates__template_id__runs_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/template-runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Runs */
        get: operations["list_runs_chat_template_runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/template-runs/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Run */
        get: operations["get_run_chat_template_runs__run_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/chat/template-runs/{run_id}/items/{index}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Execute Item */
        post: operations["execute_item_chat_template_runs__run_id__items__index__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Root */
        get: operations["root__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** AIConfigCreate */
        AIConfigCreate: {
            /** Scope */
            scope: string;
            /**
             * Target Id
             * @default
             */
            target_id: string;
            /** Provider */
            provider: string;
            /** Api Key */
            api_key: string;
            /** Model */
            model: string;
            /**
             * Temperature
             * @default 0.7
             */
            temperature: number;
            /**
             * Api Type
             * @default openai
             */
            api_type: string;
            /**
             * Base Url
             * @default
             */
            base_url: string;
            manual_pricing?: components["schemas"]["ManualPricing"] | null;
        };
        /** AIConfigTestDraft */
        AIConfigTestDraft: {
            /** Api Type */
            api_type: string;
            /** Base Url */
            base_url: string;
            /**
             * Api Key
             * @default
             */
            api_key: string;
            /** Config Id */
            config_id?: number | null;
        };
        /** AIConfigUpdate */
        AIConfigUpdate: {
            /** Scope */
            scope: string;
            /**
             * Target Id
             * @default
             */
            target_id: string;
            /** Provider */
            provider: string;
            /**
             * Api Key
             * @default
             */
            api_key: string;
            /** Model */
            model: string;
            /**
             * Temperature
             * @default 0.7
             */
            temperature: number;
            /**
             * Api Type
             * @default openai
             */
            api_type: string;
            /**
             * Base Url
             * @default
             */
            base_url: string;
            manual_pricing?: components["schemas"]["ManualPricing"] | null;
        };
        /** BranchCreate */
        BranchCreate: {
            /** Code */
            code: string;
            /** Name */
            name: string;
            /** Company Code */
            company_code: string;
            /**
             * Address
             * @default
             */
            address: string;
        };
        /** BranchStatusUpdate */
        BranchStatusUpdate: {
            /** Is Active */
            is_active: boolean;
        };
        /** BranchUpdate */
        BranchUpdate: {
            /** Name */
            name: string;
            /**
             * Address
             * @default
             */
            address: string;
            /**
             * Is Active
             * @default true
             */
            is_active: boolean;
        };
        /**
         * ChatExplainRequest
         * @description Review 3.16: penjelasan hanya untuk hasil tersimpan milik pengguna sendiri.
         *
         *     Pertanyaan, SQL, dan baris diambil dari jawaban tersimpan (`query_id`), bukan dari klien.
         *     Field lama (`question`, `sql`, `rows`) dari klien lama diabaikan oleh model ini.
         */
        ChatExplainRequest: {
            /** Branch Code */
            branch_code: string;
            /** Query Id */
            query_id: number;
            /** Conversation Id */
            conversation_id?: number | null;
            /** Tab Id */
            tab_id?: string | null;
        };
        /** ChatExportExcelRequest */
        ChatExportExcelRequest: {
            /** Branch Code */
            branch_code: string;
            /**
             * Question
             * @default Laporan Data Dealer
             */
            question: string;
            /** Tab Name */
            tab_name?: string | null;
            /** Rows */
            rows?: unknown[];
            /** Columns */
            columns?: string[];
            /** Sql */
            sql?: string | null;
            /** Query Id */
            query_id?: number | null;
            /** Conversation Id */
            conversation_id?: number | null;
            /** Tab Id */
            tab_id?: string | null;
            /** Tabs */
            tabs?: {
                [key: string]: unknown;
            }[] | null;
        };
        /** ChatQueryRequest */
        ChatQueryRequest: {
            /** Question */
            question: string;
            /** Branch Code */
            branch_code: string;
            /** Conversation Id */
            conversation_id?: number | null;
            template_scope?: components["schemas"]["TemplateScope"] | null;
        };
        /** CompanyAdminBuat */
        CompanyAdminBuat: {
            /** User Id */
            user_id: number;
            /** Company Code */
            company_code: string;
            /** Branch Codes */
            branch_codes?: string[];
        };
        /** CompanyCreate */
        CompanyCreate: {
            /** Code */
            code: string;
            /** Name */
            name: string;
            /**
             * Address
             * @default
             */
            address: string;
        };
        /** CompanyRoleAssignment */
        CompanyRoleAssignment: {
            /** Company Code */
            company_code: string;
            /** Role */
            role: string;
            /** Branch Codes */
            branch_codes?: string[];
        };
        /** CompanyUpdate */
        CompanyUpdate: {
            /** Name */
            name: string;
            /**
             * Address
             * @default
             */
            address: string;
            /**
             * Is Active
             * @default true
             */
            is_active: boolean;
        };
        /** ConnectionOptions */
        ConnectionOptions: {
            /**
             * Tls Mode
             * @default verify
             * @enum {string}
             */
            tls_mode: "verify" | "require" | "disable";
            /** Ca File */
            ca_file?: string | null;
            /** Server Hostname */
            server_hostname?: string | null;
        };
        /** DatasetBuat */
        DatasetBuat: {
            /** Kode */
            kode: string;
            /** Nama */
            nama: string;
            /**
             * Deskripsi
             * @default
             */
            deskripsi: string;
            /** Sumber Sql From */
            sumber_sql_from: string;
            /** Filter Wajib */
            filter_wajib?: components["schemas"]["FilterWajib"][];
            /** Kolom Tanggal */
            kolom_tanggal?: string | null;
            /** Grain */
            grain: string;
            /** Dimensi */
            dimensi?: components["schemas"]["Dimensi"][];
            /** Domain */
            domain?: ("penjualan_unit" | "pembelian" | "servis" | "stok") | null;
        };
        /** DatasetUbah */
        DatasetUbah: {
            /** Nama */
            nama?: string | null;
            /** Deskripsi */
            deskripsi?: string | null;
            /** Sumber Sql From */
            sumber_sql_from?: string | null;
            /** Filter Wajib */
            filter_wajib?: components["schemas"]["FilterWajib"][] | null;
            /** Kolom Tanggal */
            kolom_tanggal?: string | null;
            /**
             * Hapus Kolom Tanggal
             * @default false
             */
            hapus_kolom_tanggal: boolean;
            /** Grain */
            grain?: string | null;
            /** Dimensi */
            dimensi?: components["schemas"]["Dimensi"][] | null;
            /** Aktif */
            aktif?: boolean | null;
            /** Domain */
            domain?: ("penjualan_unit" | "pembelian" | "servis" | "stok" | "") | null;
        };
        /** DbConnectionCreate */
        DbConnectionCreate: {
            /**
             * Db Engine
             * @default postgresql
             * @enum {string}
             */
            db_engine: "postgresql" | "mysql" | "mariadb" | "sqlserver" | "clickhouse";
            /** Db Name */
            db_name: string;
            /** Db Port */
            db_port?: number | null;
            /** Db Schemas */
            db_schemas?: string[] | null;
            connection_options?: components["schemas"]["ConnectionOptions"];
            /**
             * Source Revision
             * @default 1
             */
            source_revision: number;
            /** Server Version */
            server_version?: string | null;
            /** Table Case Sensitive */
            table_case_sensitive?: boolean | null;
            /** Column Case Sensitive */
            column_case_sensitive?: boolean | null;
            /** Name */
            name: string;
            /** Db Host */
            db_host: string;
            /** Db Username */
            db_username: string;
            /** Db Password */
            db_password: string;
        };
        /** DbConnectionStatusUpdate */
        DbConnectionStatusUpdate: {
            /** Is Active */
            is_active: boolean;
        };
        /** DeskripsiHapus */
        DeskripsiHapus: {
            /** Tabel */
            tabel: string;
            /** Kolom */
            kolom?: string | null;
        };
        /** DeskripsiSimpan */
        DeskripsiSimpan: {
            /** Tabel */
            tabel: string;
            /** Kolom */
            kolom?: string | null;
            /** Deskripsi */
            deskripsi: string;
        };
        /** Dimensi */
        Dimensi: {
            /** Kolom */
            kolom: string;
            /**
             * Label
             * @default
             */
            label: string;
        };
        /** EvalCaseCreate */
        EvalCaseCreate: {
            /** Pertanyaan */
            pertanyaan: string;
            /**
             * Sql Harapan
             * @default
             */
            sql_harapan: string;
            /** Catatan */
            catatan?: string | null;
            /**
             * Jenis Harapan
             * @default data
             * @enum {string}
             */
            jenis_harapan: "data" | "klarifikasi" | "penolakan";
            /** Giliran Awal */
            giliran_awal?: string[] | null;
            /** Aktif */
            aktif?: boolean | null;
        };
        /** EvalCaseUpdate */
        EvalCaseUpdate: {
            /** Pertanyaan */
            pertanyaan?: string | null;
            /** Sql Harapan */
            sql_harapan?: string | null;
            /** Catatan */
            catatan?: string | null;
            /** Aktif */
            aktif?: boolean | null;
            /** Giliran Awal */
            giliran_awal?: string[] | null;
        };
        /** EvalSqlPreview */
        EvalSqlPreview: {
            /** Sql Harapan */
            sql_harapan: string;
        };
        /** FetchModelsRequest */
        FetchModelsRequest: {
            /** Provider */
            provider: string;
            /**
             * Api Key
             * @default
             */
            api_key: string;
            /**
             * Api Type
             * @default openai
             */
            api_type: string;
            /**
             * Base Url
             * @default
             */
            base_url: string;
            /** Config Id */
            config_id?: number | null;
        };
        /** FilterUsulan */
        FilterUsulan: {
            /** Kolom */
            kolom: string;
            /**
             * Operator
             * @default bukan_benar
             * @enum {string}
             */
            operator: "bukan_benar" | "=";
            /** Nilai */
            nilai?: boolean | null;
        };
        /** FilterWajib */
        FilterWajib: {
            /** Kolom */
            kolom: string;
            /**
             * Operator
             * @enum {string}
             */
            operator: "=" | "<>" | "in" | "not_in" | "is_null" | "is_not_null" | "bukan_benar";
            /** Nilai */
            nilai?: unknown;
        };
        /** GlobalKBItemCreate */
        GlobalKBItemCreate: {
            /**
             * Kind
             * @description Jenis item: 'text' (aturan/deskripsi) atau 'example' (Q->SQL)
             * @enum {string}
             */
            kind: "text" | "example";
            /**
             * Content
             * @description Isi teks atau deskripsi
             */
            content: string;
            /**
             * Question
             * @description Pertanyaan untuk kind='example'
             */
            question?: string | null;
            /**
             * Sql Example
             * @description Contoh SQL untuk kind='example'
             */
            sql_example?: string | null;
            /**
             * Metadata
             * @description Metadata JSON opsional
             */
            metadata?: {
                [key: string]: unknown;
            } | null;
        };
        /** GlobalKBItemUpdate */
        GlobalKBItemUpdate: {
            /** Kind */
            kind?: ("text" | "example") | null;
            /** Content */
            content?: string | null;
            /** Question */
            question?: string | null;
            /** Sql Example */
            sql_example?: string | null;
            /** Metadata */
            metadata?: {
                [key: string]: unknown;
            } | null;
        };
        /** GlosariumKirim */
        GlosariumKirim: {
            /** Items */
            items?: {
                [key: string]: unknown;
            }[];
        };
        /** GrantKategori */
        GrantKategori: {
            /** Company Code */
            company_code: string;
            /** Branch Code */
            branch_code?: string | null;
            /** Kategori Ids */
            kategori_ids?: number[];
            /** Izin Ids */
            izin_ids?: number[] | null;
            /** Tolak Ids */
            tolak_ids?: number[];
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** IncidentStatusUpdate */
        IncidentStatusUpdate: {
            /**
             * Status
             * @enum {string}
             */
            status: "open" | "acknowledged" | "resolved";
        };
        /** KategoriBuat */
        KategoriBuat: {
            /** Nama */
            nama: string;
            /** Kode */
            kode?: string | null;
            /**
             * Deskripsi
             * @default
             */
            deskripsi: string;
            /** Parent Id */
            parent_id?: number | null;
            /**
             * Urutan
             * @default 0
             */
            urutan: number;
        };
        /** KategoriUbah */
        KategoriUbah: {
            /** Nama */
            nama?: string | null;
            /** Deskripsi */
            deskripsi?: string | null;
            /** Parent Id */
            parent_id?: number | null;
            /**
             * Ubah Parent
             * @default false
             */
            ubah_parent: boolean;
            /** Urutan */
            urutan?: number | null;
            /** Is Active */
            is_active?: boolean | null;
        };
        /** KesiapanWajib */
        KesiapanWajib: {
            /** Branch Code */
            branch_code: string;
            /** Aktif */
            aktif: boolean;
        };
        /** KonfirmasiUsulan */
        KonfirmasiUsulan: {
            /** Tabel */
            tabel: string;
            /** Kolom Tanggal */
            kolom_tanggal: string;
            /** Kolom Nominal */
            kolom_nominal?: string | null;
            /** Filter Wajib */
            filter_wajib?: components["schemas"]["FilterUsulan"][];
            /**
             * Domain
             * @enum {string}
             */
            domain: "penjualan_unit" | "pembelian" | "servis" | "stok";
            /** Kode */
            kode?: string | null;
            /** Nama */
            nama?: string | null;
        };
        /** LoginRequest */
        LoginRequest: {
            /** Username */
            username: string;
            /** Password */
            password: string;
        };
        /** LoginResponse */
        LoginResponse: {
            /** Access Token */
            access_token: string;
            /**
             * Token Type
             * @default bearer
             */
            token_type: string;
            /** User Id */
            user_id: number;
            /** Username */
            username: string;
            /** Role */
            role: string;
            /** Allowed Branches */
            allowed_branches: string[];
            /** Branch Roles */
            branch_roles?: {
                [key: string]: string;
            };
            /**
             * Is Root Admin
             * @default false
             */
            is_root_admin: boolean;
            /**
             * Is Platform Admin
             * @default false
             */
            is_platform_admin: boolean;
            /**
             * Is Company Admin
             * @default false
             */
            is_company_admin: boolean;
            /** Companies */
            companies?: string[];
            /** Admin Branches */
            admin_branches?: string[];
            /** Csrf Token */
            csrf_token?: string | null;
        };
        /** ManualPricing */
        ManualPricing: {
            /** Input Per Million */
            input_per_million: number | string;
            /** Output Per Million */
            output_per_million: number | string;
            /** Cached Input Per Million */
            cached_input_per_million?: number | string | null;
            /** Currency */
            currency: string;
        };
        /**
         * MeResponse
         * @description Keadaan akun yang dibaca ULANG dari DB, bukan dari token.
         *
         *     Frontend menyimpan `user_data` di localStorage dan memakainya untuk memilih
         *     menu, jadi tanpa endpoint ini menu mengikuti keadaan saat login: setelah
         *     akses admin dicabut, menu panel tetap tampil sampai pengguna logout.
         *     Bentuknya sama dengan LoginResponse supaya frontend bisa menimpanya utuh.
         */
        MeResponse: {
            /** User Id */
            user_id: number;
            /** Username */
            username: string;
            /** Role */
            role: string;
            /** Allowed Branches */
            allowed_branches: string[];
            /** Branch Roles */
            branch_roles?: {
                [key: string]: string;
            };
            /**
             * Is Root Admin
             * @default false
             */
            is_root_admin: boolean;
            /**
             * Is Platform Admin
             * @default false
             */
            is_platform_admin: boolean;
            /**
             * Is Company Admin
             * @default false
             */
            is_company_admin: boolean;
            /** Companies */
            companies?: string[];
            /** Admin Branches */
            admin_branches?: string[];
            /** Csrf Token */
            csrf_token?: string | null;
        };
        /** MetrikBuat */
        MetrikBuat: {
            /** Kode */
            kode: string;
            /** Nama */
            nama: string;
            /** Sinonim */
            sinonim?: string[];
            /**
             * Deskripsi
             * @default
             */
            deskripsi: string;
            /** Ekspresi */
            ekspresi: string;
            /** Aditif */
            aditif: boolean;
            /**
             * Satuan
             * @enum {string}
             */
            satuan: "rupiah" | "unit" | "dokumen" | "persen" | "hari" | "lainnya";
        };
        /** MetrikUbah */
        MetrikUbah: {
            /** Nama */
            nama?: string | null;
            /** Sinonim */
            sinonim?: string[] | null;
            /** Deskripsi */
            deskripsi?: string | null;
            /** Ekspresi */
            ekspresi?: string | null;
            /** Aditif */
            aditif?: boolean | null;
            /** Satuan */
            satuan?: ("rupiah" | "unit" | "dokumen" | "persen" | "hari" | "lainnya") | null;
            /** Aktif */
            aktif?: boolean | null;
        };
        /** ModeSumber */
        ModeSumber: {
            /**
             * Mode
             * @enum {string}
             */
            mode: "lama" | "kategori";
        };
        /** ObjekPeta */
        ObjekPeta: {
            /**
             * Tipe
             * @enum {string}
             */
            tipe: "tabel" | "view" | "kolom";
            /** Tabel */
            tabel: string;
            /** Kolom */
            kolom?: string | null;
        };
        /** PasanganKolom */
        PasanganKolom: {
            /** Asal */
            asal: string;
            /** Tujuan */
            tujuan: string;
        };
        /** PemetaanBulk */
        PemetaanBulk: {
            /** Kategori Id */
            kategori_id: number;
            /** Objek */
            objek: components["schemas"]["ObjekPeta"][];
            /**
             * Ganti
             * @default true
             */
            ganti: boolean;
        };
        /** PemetaanHapus */
        PemetaanHapus: {
            /** Objek */
            objek: components["schemas"]["ObjekPeta"][];
        };
        /**
         * PenggunaBuat
         * @description Akun baru di dalam wilayah admin perusahaan/cabang.
         */
        PenggunaBuat: {
            /** Username */
            username: string;
            /** Password */
            password: string;
            /** Email */
            email?: string | null;
            /** Company Code */
            company_code: string;
            /**
             * Role
             * @default user
             */
            role: string;
            /** Branch Codes */
            branch_codes?: string[];
        };
        /** PenggunaStatus */
        PenggunaStatus: {
            /** Company Code */
            company_code: string;
            /** Is Active */
            is_active: boolean;
        };
        /**
         * PenggunaUbah
         * @description Ubah akun. Field None berarti tidak diubah.
         */
        PenggunaUbah: {
            /** Company Code */
            company_code: string;
            /** Email */
            email?: string | null;
            /** Password */
            password?: string | null;
            /** Role */
            role?: string | null;
            /** Branch Codes */
            branch_codes?: string[] | null;
        };
        /** PeriodChoice */
        PeriodChoice: {
            /**
             * Kind
             * @default question
             * @enum {string}
             */
            kind: "question" | "today" | "month" | "3_months" | "6_months" | "12_months" | "custom" | "relative";
            /** Start */
            start?: string | null;
            /** End */
            end?: string | null;
            /**
             * Amount
             * @default 2
             */
            amount: number;
            /**
             * Unit
             * @default month
             * @enum {string}
             */
            unit: "day" | "week" | "month" | "year";
            /**
             * Complete
             * @default false
             */
            complete: boolean;
        };
        /** PilihanUsulan */
        PilihanUsulan: {
            /** Tabel */
            tabel: string;
            /** Kolom Tanggal */
            kolom_tanggal: string;
            /** Kolom Nominal */
            kolom_nominal?: string | null;
            /** Filter Wajib */
            filter_wajib?: components["schemas"]["FilterUsulan"][];
        };
        /** PlatformAdminBuat */
        PlatformAdminBuat: {
            /** User Id */
            user_id: number;
        };
        /** ProfilJalankan */
        ProfilJalankan: {
            /** Tabel */
            tabel: string[];
        };
        /** QuestionOptions */
        QuestionOptions: {
            period?: components["schemas"]["PeriodChoice"] | null;
            /** Grain */
            grain?: ("question" | "day" | "month" | "year") | null;
            /**
             * Replace Explicit
             * @default false
             */
            replace_explicit: boolean;
        };
        /** QuotaUpdate */
        QuotaUpdate: {
            /** Daily Token Quota */
            daily_token_quota?: number | null;
            /** Daily Cost Quota Usd */
            daily_cost_quota_usd?: number | string | null;
            /** Monthly Cost Quota Usd */
            monthly_cost_quota_usd?: number | string | null;
            /** Quota Period */
            quota_period?: string | null;
            /** Quota Reset Time */
            quota_reset_time?: string | null;
            /** Quota Timezone */
            quota_timezone?: string | null;
            /** Subscription Starts At */
            subscription_starts_at?: string | null;
            /** Subscription Ends At */
            subscription_ends_at?: string | null;
            /** Subscription Grace Days */
            subscription_grace_days?: number | null;
            /** Subscription Suspended */
            subscription_suspended?: boolean | null;
        };
        /** RelasiPilihan */
        RelasiPilihan: {
            /** Dataset Asal Id */
            dataset_asal_id: number;
            /** Dataset Tujuan Id */
            dataset_tujuan_id: number;
            /** Pasangan Kolom */
            pasangan_kolom: components["schemas"]["PasanganKolom"][];
            /**
             * Sumber Usulan
             * @default manual
             * @enum {string}
             */
            sumber_usulan: "foreign_key" | "profil" | "manual";
        };
        /** RelasiStatus */
        RelasiStatus: {
            /**
             * Status
             * @enum {string}
             */
            status: "usulan" | "disahkan" | "ditolak";
        };
        /** RoleBuat */
        RoleBuat: {
            /** Company Code */
            company_code: string;
            /** Role */
            role: string;
            /** Label */
            label: string;
            /**
             * Description
             * @default
             */
            description: string;
        };
        /**
         * RoleCakupanUpdate
         * @description Setelan role yang berlaku lintas perusahaan.
         *
         *     Akses tabel tidak ada di sini: itu milik kategori di Role Perusahaan.
         */
        RoleCakupanUpdate: {
            /**
             * Allowed Branches Mode
             * @default own
             */
            allowed_branches_mode: string;
            /** Denied Columns */
            denied_columns?: string[];
        };
        /** RoleCreate */
        RoleCreate: {
            /** Role */
            role: string;
            /** Label */
            label: string;
            /**
             * Description
             * @default
             */
            description: string;
        };
        /** RoleSourceUpdate */
        RoleSourceUpdate: {
            /**
             * Permission Mode
             * @default allow
             */
            permission_mode: string;
            /** Allowed Tables */
            allowed_tables?: string[];
            /** Denied Tables */
            denied_tables?: string[];
            /** Denied Columns */
            denied_columns?: string[];
        };
        /** RoleUpdate */
        RoleUpdate: {
            /**
             * Permission Mode
             * @default allow
             */
            permission_mode: string;
            /** Allowed Tables */
            allowed_tables?: string[];
            /** Denied Tables */
            denied_tables?: string[];
            /** Denied Columns */
            denied_columns?: string[];
            /**
             * Allowed Branches Mode
             * @default own
             */
            allowed_branches_mode: string;
        };
        /** RunInput */
        RunInput: {
            /** Branch Code */
            branch_code: string;
            /** Variables */
            variables?: {
                [key: string]: string;
            };
            settings?: components["schemas"]["TemplateSettings"] | null;
            /** Preview Fingerprint */
            preview_fingerprint?: string | null;
            /** Submission Id */
            submission_id?: string | null;
        };
        /** SalinKatalog */
        SalinKatalog: {
            /** Sumber Id */
            sumber_id: number;
            /**
             * Terapkan
             * @default false
             */
            terapkan: boolean;
        };
        /** TemplateInput */
        TemplateInput: {
            /** Name */
            name: string;
            /** Questions */
            questions: string[];
            settings?: components["schemas"]["TemplateSettings"];
        };
        /** TemplateScope */
        TemplateScope: {
            /** Start */
            start?: string | null;
            /** End Exclusive */
            end_exclusive?: string | null;
            /**
             * Grain
             * @default question
             * @enum {string}
             */
            grain: "question" | "day" | "month" | "year";
            /**
             * Origin
             * @default template_form
             */
            origin: string;
            /**
             * Replace Explicit
             * @default false
             */
            replace_explicit: boolean;
        };
        /** TemplateSettings */
        TemplateSettings: {
            period?: components["schemas"]["PeriodChoice"];
            /**
             * Grain
             * @default question
             * @enum {string}
             */
            grain: "question" | "day" | "month" | "year";
            /** Question Options */
            question_options?: components["schemas"]["QuestionOptions"][];
        };
        /** TenantCreate */
        TenantCreate: {
            /** Branch Code */
            branch_code: string;
            /** Db Connection Id */
            db_connection_id: number;
        };
        /** TenantStatusUpdate */
        TenantStatusUpdate: {
            /** Is Active */
            is_active: boolean;
        };
        /** TenantZonaWaktuUpdate */
        TenantZonaWaktuUpdate: {
            /** Zona Waktu Data */
            zona_waktu_data: string;
        };
        /** UjiSilangSimpan */
        UjiSilangSimpan: {
            /** Tahun */
            tahun: number;
            /** Jumlah Pembanding */
            jumlah_pembanding?: number | null;
            /** Nominal Pembanding */
            nominal_pembanding?: number | null;
            /** Sumber Pembanding */
            sumber_pembanding: string;
            /** Penjelasan */
            penjelasan?: string | null;
            /** Metrik Kode */
            metrik_kode?: string | null;
        };
        /** UserCreate */
        UserCreate: {
            /** Username */
            username: string;
            /** Email */
            email?: string | null;
            /** Password */
            password: string;
            /**
             * Role
             * @default user
             */
            role: string;
            /**
             * Branch Codes
             * @default []
             */
            branch_codes: string[];
            /** Company Roles */
            company_roles?: components["schemas"]["CompanyRoleAssignment"][] | null;
        };
        /** UserStatusUpdate */
        UserStatusUpdate: {
            /** Is Active */
            is_active: boolean;
        };
        /** UserUpdate */
        UserUpdate: {
            /** Email */
            email?: string | null;
            /** Role */
            role?: string | null;
            /** Password */
            password?: string | null;
            /** Branch Codes */
            branch_codes?: string[] | null;
            /** Company Roles */
            company_roles?: components["schemas"]["CompanyRoleAssignment"][] | null;
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    login_auth_login_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LoginRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LoginResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    logout_auth_logout_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    me_auth_me_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MeResponse"];
                };
            };
        };
    };
    get_companies_admin_companies_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    create_company_admin_companies_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CompanyCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_company_admin_companies__code__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                code: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CompanyUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_company_admin_companies__code__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                code: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_branches_admin_branches_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    create_branch_admin_branches_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BranchCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_branch_admin_branches__code__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                code: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BranchUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_branch_admin_branches__code__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                code: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_branch_status_admin_branches__code__status_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                code: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BranchStatusUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_branches_with_tenants_admin_branches_with_tenants_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_users_admin_users_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    create_user_admin_users_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UserCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_user_admin_users__user_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UserUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_user_admin_users__user_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_user_status_admin_users__user_id__status_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UserStatusUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_db_engines_admin_db_engines_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_db_connections_admin_db_connections_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    create_db_connection_admin_db_connections_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DbConnectionCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_db_connection_admin_db_connections__conn_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                conn_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DbConnectionCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_db_connection_admin_db_connections__conn_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                conn_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_db_connection_status_admin_db_connections__conn_id__status_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                conn_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DbConnectionStatusUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    test_db_connection_admin_db_connections__conn_id__test_connection_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                conn_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    status_semua_koneksi_admin_db_connections_status_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    test_all_db_connections_admin_db_connections_test_all_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_tenants_admin_tenants_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    create_tenant_admin_tenants_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TenantCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_tenant_admin_tenants__branch_code__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TenantCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_tenant_admin_tenants__branch_code__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_tenant_status_admin_tenants__branch_code__status_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TenantStatusUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_tenant_zona_waktu_admin_tenants__branch_code__zona_waktu_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TenantZonaWaktuUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_tenant_permanen_admin_tenants__branch_code__permanen_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    test_tenant_connection_admin_tenants__branch_code__test_connection_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    refresh_tenant_schema_admin_tenants__branch_code__refresh_schema_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_knowledge_base_admin_tenants__branch_code__knowledge_base_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_knowledge_base_admin_tenants__branch_code__knowledge_base_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    [key: string]: unknown;
                };
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    validate_knowledge_base_admin_tenants__branch_code__knowledge_base_validate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    [key: string]: unknown;
                };
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    sync_global_kb_admin_global_kb_sync_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    global_kb_stats_admin_global_kb_stats_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_global_kb_items_admin_global_kb_items_get: {
        parameters: {
            query?: {
                kind?: string | null;
                q?: string | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_global_kb_item_admin_global_kb_items_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GlobalKBItemCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_global_kb_item_admin_global_kb_items__item_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                item_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_global_kb_item_admin_global_kb_items__item_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                item_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GlobalKBItemUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_global_kb_item_admin_global_kb_items__item_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                item_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_eval_cases_admin_tenants__branch_code__eval_cases_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_eval_case_admin_tenants__branch_code__eval_cases_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EvalCaseCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pratinjau_sql_harapan_admin_tenants__branch_code__eval_cases_preview_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EvalSqlPreview"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_eval_case_admin_tenants__branch_code__eval_cases__case_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
                case_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EvalCaseUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_eval_case_admin_tenants__branch_code__eval_cases__case_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
                case_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_eval_admin_tenants__branch_code__eval_run_post: {
        parameters: {
            query: {
                /** @description ID pengguna aktif yang berhak chat di cabang ini */
                tester_user_id: number;
                /** @description Maks kasus per run (default semua kasus aktif) */
                batas?: number | null;
            };
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_eval_runs_admin_tenants__branch_code__eval_runs_get: {
        parameters: {
            query?: {
                limit?: number;
            };
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_eval_run_detail_admin_tenants__branch_code__eval_runs__run_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
                run_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_ai_configs_admin_ai_configs_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    create_ai_config_admin_ai_configs_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AIConfigCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_ai_config_admin_ai_configs__config_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                config_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AIConfigUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_ai_config_admin_ai_configs__config_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                config_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    test_ai_config_admin_ai_configs__config_id__test_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                config_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    fetch_models_from_provider_admin_ai_providers_models_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["FetchModelsRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    test_ai_config_draft_admin_ai_configs_test_draft_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AIConfigTestDraft"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    test_all_ai_configs_admin_ai_configs_test_all_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_audit_logs_llm_admin_audit_logs_llm_get: {
        parameters: {
            query?: {
                page?: number;
                per_page?: number;
                period?: string | null;
                date_from?: string | null;
                date_to?: string | null;
                branch_code?: string | null;
                branch_codes?: string[] | null;
                company_code?: string | null;
                q?: string | null;
                sumber?: string;
                log?: number | null;
                fase?: string[] | null;
                hasil?: string[] | null;
                provider?: string[] | null;
                sort_by?: string;
                sort_dir?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_audit_logs_sql_admin_audit_logs_sql_get: {
        parameters: {
            query?: {
                page?: number;
                per_page?: number;
                period?: string | null;
                date_from?: string | null;
                date_to?: string | null;
                branch_code?: string | null;
                branch_codes?: string[] | null;
                company_code?: string | null;
                q?: string | null;
                sumber?: string;
                log?: number | null;
                hasil?: string[] | null;
                gerbang?: string[] | null;
                sort_by?: string;
                sort_dir?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_audit_logs_admin_admin_audit_logs_admin_get: {
        parameters: {
            query?: {
                page?: number;
                per_page?: number;
                period?: string | null;
                date_from?: string | null;
                date_to?: string | null;
                branch_code?: string | null;
                branch_codes?: string[] | null;
                company_code?: string | null;
                q?: string | null;
                aksi?: string[] | null;
                result_status?: string[] | null;
                sort_by?: string;
                sort_dir?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_audit_logs_admin_audit_logs_get: {
        parameters: {
            query?: {
                page?: number;
                per_page?: number;
                status?: string[] | null;
                result_status?: string[] | null;
                period?: string | null;
                category?: string[] | null;
                provider?: string[] | null;
                sumber?: string;
                q?: string | null;
                branch_code?: string | null;
                branch_codes?: string[] | null;
                company_code?: string | null;
                date_from?: string | null;
                date_to?: string | null;
                sort_by?: string;
                sort_dir?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    audit_log_options_admin_audit_logs_options_get: {
        parameters: {
            query?: {
                bagian?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    audit_log_detail_admin_audit_logs__audit_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                audit_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    incident_summary_admin_errors_summary_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_incidents_admin_errors_get: {
        parameters: {
            query?: {
                status?: "open" | "acknowledged" | "resolved" | "all";
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_incident_status_admin_errors__incident_id__status_patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                incident_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["IncidentStatusUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_dashboard_admin_ai_metrics_dashboard_get: {
        parameters: {
            query?: {
                period?: string;
                branch_code?: string | null;
                branch_codes?: string[] | null;
                company_code?: string | null;
                date_from?: string | null;
                date_to?: string | null;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_ai_quotas_admin_ai_quotas_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    update_ai_quota_admin_ai_quotas__branch_code__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["QuotaUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reset_ai_quota_admin_ai_quotas__branch_code__reset_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_code: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_roles_admin_roles_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    create_role_admin_roles_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RoleCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_role_sources_admin_roles_sources_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_role_source_mappings_admin_roles__role__sources_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_role_source_admin_roles__role__sources__db_connection_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role: string;
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_role_source_admin_roles__role__sources__db_connection_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role: string;
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RoleSourceUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_role_admin_roles__role__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RoleUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_role_cakupan_admin_roles__role__cakupan_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_role_cakupan_admin_roles__role__cakupan_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RoleCakupanUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    daftar_kategori_admin_kategori_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    buat_kategori_admin_kategori_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["KategoriBuat"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ubah_kategori_admin_kategori__kategori_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                kategori_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["KategoriUbah"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    hapus_kategori_admin_kategori__kategori_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                kategori_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    daftar_sumber_admin_kategori_sumber_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    ringkasan_sumber_admin_kategori_sumber__db_connection_id__ringkasan_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    katalog_objek_admin_kategori_sumber__db_connection_id__katalog_get: {
        parameters: {
            query?: {
                cari?: string | null;
                hanya_belum?: boolean;
                tipe?: string | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cari_objek_admin_kategori_sumber__db_connection_id__objek_get: {
        parameters: {
            query?: {
                cari?: string | null;
                kategori_id?: number | null;
                kategori_ids?: string | null;
                tipe?: string | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    petakan_objek_admin_kategori_sumber__db_connection_id__pemetaan_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PemetaanBulk"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    lepas_pemetaan_admin_kategori_sumber__db_connection_id__pemetaan_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PemetaanHapus"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pratinjau_aktivasi_admin_kategori_sumber__db_connection_id__pratinjau_aktivasi_get: {
        parameters: {
            query?: {
                branch_code?: string | null;
            };
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ubah_mode_admin_kategori_sumber__db_connection_id__mode_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ModeSumber"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    daftar_dataset_admin_katalog_sumber__db_connection_id__dataset_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    buat_dataset_admin_katalog_sumber__db_connection_id__dataset_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DatasetBuat"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    periksa_dataset_admin_katalog_sumber__db_connection_id__dataset_periksa_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DatasetBuat"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    detail_dataset_admin_katalog_dataset__dataset_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ubah_dataset_admin_katalog_dataset__dataset_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DatasetUbah"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    hapus_dataset_admin_katalog_dataset__dataset_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    buat_metrik_admin_katalog_dataset__dataset_id__metrik_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MetrikBuat"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    detail_metrik_admin_katalog_metrik__metrik_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                metrik_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ubah_metrik_admin_katalog_metrik__metrik_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                metrik_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MetrikUbah"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    hapus_metrik_admin_katalog_metrik__metrik_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                metrik_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    sahkan_metrik_admin_katalog_metrik__metrik_id__sahkan_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                metrik_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cabut_pengesahan_admin_katalog_metrik__metrik_id__cabut_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                metrik_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    riwayat_admin_katalog__entitas___entitas_id__riwayat_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                entitas: "dataset" | "metrik";
                entitas_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    objek_tabel_admin_katalog_sumber__db_connection_id__tabel_get: {
        parameters: {
            query: {
                nama: string;
            };
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    daftar_deskripsi_admin_katalog_sumber__db_connection_id__deskripsi_get: {
        parameters: {
            query?: {
                tabel?: string | null;
            };
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    simpan_deskripsi_admin_katalog_sumber__db_connection_id__deskripsi_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeskripsiSimpan"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    hapus_deskripsi_admin_katalog_sumber__db_connection_id__deskripsi_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeskripsiHapus"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    salin_katalog_admin_katalog_sumber__db_connection_id__salin_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SalinKatalog"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    kandidat_profil_admin_katalog_sumber__db_connection_id__profil_kandidat_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    daftar_profil_admin_katalog_sumber__db_connection_id__profil_get: {
        parameters: {
            query?: {
                tabel?: string | null;
            };
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    jalankan_profil_admin_katalog_sumber__db_connection_id__profil_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProfilJalankan"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    usulan_definisi_admin_katalog_sumber__db_connection_id__usulan_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    dampak_usulan_admin_katalog_sumber__db_connection_id__usulan_dampak_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PilihanUsulan"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    konfirmasi_usulan_admin_katalog_sumber__db_connection_id__usulan_konfirmasi_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["KonfirmasiUsulan"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    daftar_uji_silang_admin_katalog_dataset__dataset_id__uji_silang_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    simpan_uji_silang_admin_katalog_dataset__dataset_id__uji_silang_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UjiSilangSimpan"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    hapus_uji_silang_admin_katalog_dataset__dataset_id__uji_silang__tahun__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: number;
                tahun: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    daftar_relasi_admin_katalog_sumber__db_connection_id__relasi_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    simpan_relasi_admin_katalog_sumber__db_connection_id__relasi_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RelasiPilihan"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    usulan_relasi_admin_katalog_sumber__db_connection_id__relasi_usulan_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    bukti_relasi_admin_katalog_sumber__db_connection_id__relasi_bukti_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RelasiPilihan"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    status_relasi_admin_katalog_relasi__relasi_id__status_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                relasi_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RelasiStatus"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    hapus_relasi_admin_katalog_relasi__relasi_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                relasi_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    kesiapan_sumber_admin_katalog_sumber__db_connection_id__kesiapan_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    kesiapan_wajib_admin_katalog_sumber__db_connection_id__kesiapan_wajib_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                db_connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["KesiapanWajib"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    terima_sidik_tipe_admin_katalog_dataset__dataset_id__sidik_tipe_terima_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    daftar_platform_admin_admin_platform_admins_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    angkat_platform_admin_admin_platform_admins_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PlatformAdminBuat"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cabut_platform_admin_admin_platform_admins__user_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    daftar_company_admin_admin_company_admins_get: {
        parameters: {
            query?: {
                company_code?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    angkat_company_admin_admin_company_admins_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CompanyAdminBuat"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cabut_company_admin_admin_company_admins__user_id___company_code__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: number;
                company_code: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ringkasan_admin_perusahaan_ringkasan_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    katalog_kategori_admin_perusahaan_katalog_kategori_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    daftar_cabang_admin_perusahaan_cabang_get: {
        parameters: {
            query: {
                company_code: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    daftar_pengguna_admin_perusahaan_pengguna_get: {
        parameters: {
            query: {
                company_code: string;
                branch_code?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    buat_pengguna_admin_perusahaan_pengguna_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PenggunaBuat"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    daftar_role_admin_perusahaan_roles_get: {
        parameters: {
            query: {
                company_code: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    buat_role_admin_perusahaan_roles_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RoleBuat"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    lihat_grant_role_admin_perusahaan_roles__role__kategori_get: {
        parameters: {
            query: {
                company_code: string;
            };
            header?: never;
            path: {
                role: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    atur_grant_role_admin_perusahaan_roles__role__kategori_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GrantKategori"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ubah_pengguna_admin_perusahaan_pengguna__user_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PenggunaUbah"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    status_pengguna_admin_perusahaan_pengguna__user_id__status_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PenggunaStatus"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    lihat_glosarium_admin_perusahaan_glosarium_get: {
        parameters: {
            query: {
                company_code: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    simpan_glosarium_perusahaan_admin_perusahaan_glosarium_put: {
        parameters: {
            query: {
                company_code: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GlosariumKirim"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    chat_runtime_config_chat_runtime_config_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    chat_branches_chat_branches_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    chat_query_chat_query_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChatQueryRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_conversations_chat_conversations_get: {
        parameters: {
            query: {
                branch_code: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_all_conversations_chat_conversations_delete: {
        parameters: {
            query: {
                branch_code: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_conversation_messages_chat_conversations__conversation_id__get: {
        parameters: {
            query?: {
                before_id?: number | null;
            };
            header?: never;
            path: {
                conversation_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_conversation_chat_conversations__conversation_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                conversation_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    chat_history_chat_history_get: {
        parameters: {
            query: {
                branch_code: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    chat_explain_chat_explain_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChatExplainRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    chat_export_excel_chat_export_excel_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChatExportExcelRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    chat_query_stream_chat_query_stream_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChatQueryRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_usage_chat_usage_get: {
        parameters: {
            query: {
                branch_code: string;
                period?: "today" | "month" | "year" | "all" | "7_days";
                offset?: number;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    layanan_ai_chat_layanan_ai_get: {
        parameters: {
            query: {
                branch_code: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_templates_chat_templates_get: {
        parameters: {
            query?: {
                page?: number | null;
                per_page?: number;
                q?: string;
                sort?: "updated" | "name";
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_template_chat_templates_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TemplateInput"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_template_chat_templates__template_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                template_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TemplateInput"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_template_chat_templates__template_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                template_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    preview_template_chat_templates__template_id__preview_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                template_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RunInput"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_run_chat_templates__template_id__runs_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                template_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RunInput"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_runs_chat_template_runs_get: {
        parameters: {
            query: {
                branch_code: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_run_chat_template_runs__run_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    execute_item_chat_template_runs__run_id__items__index__post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: number;
                index: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    root__get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
}
