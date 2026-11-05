"""Resolve account access when company-specific role assignments are configured."""

from fastapi import HTTPException


class CompanyRoleScopeUnavailable(RuntimeError):
    pass


async def resolve_company_role_scope(pool, user_id: int) -> dict | None:
    """Return per-branch roles, or None when the account still uses legacy scope.

    A present company assignment replaces the account's legacy role/branch scope
    as a whole. Every assigned role is validated before any branch is returned.
    """
    try:
        configured = await pool.fetchval(
            "SELECT configured FROM user_company_role_settings WHERE user_id = $1",
            user_id)
    except Exception as error:
        raise CompanyRoleScopeUnavailable("settings_read_failed") from error
    if configured is None:
        return None

    try:
        rows = await pool.fetch(
            "SELECT ucr.company_code, ucr.role, ucr.branch_codes, "
            "c.is_active AS company_active, rp.allowed_branches_mode, "
            "rr.is_active AS registry_active "
            "FROM user_company_roles ucr "
            "LEFT JOIN companies c ON c.code = ucr.company_code "
            "LEFT JOIN role_permissions rp ON rp.role = ucr.role "
            "LEFT JOIN role_registry rr ON rr.role = ucr.role "
            "WHERE ucr.user_id = $1 ORDER BY ucr.company_code", user_id)
    except Exception as error:
        raise CompanyRoleScopeUnavailable("assignment_read_failed") from error

    if not rows:
        return {"allowed_branches": [], "branch_roles": {}, "company_codes": []}

    branches_by_role: dict[str, list[str]] = {}
    roles_by_branch: dict[str, str] = {}
    company_codes: list[str] = []
    try:
        for row in rows:
            company = row["company_code"]
            role = row["role"]
            if (not company or not row["company_active"] or not role
                    or role == "admin" or row["registry_active"] is False):
                raise ValueError("inactive_or_invalid_assignment")
            if role != "user" and row["allowed_branches_mode"] not in {"own", "all"}:
                raise ValueError("role_permissions_missing")

            if row["allowed_branches_mode"] == "all":
                branch_rows = await pool.fetch(
                    "SELECT b.code FROM branches b JOIN companies c "
                    "ON c.code = b.company_code WHERE b.company_code = $1 "
                    "AND b.is_active = TRUE AND c.is_active = TRUE ORDER BY b.code",
                    company)
                branch_codes = [branch["code"] for branch in branch_rows]
            else:
                branch_codes = list(row["branch_codes"] or [])
                if branch_codes:
                    valid_rows = await pool.fetch(
                        "SELECT b.code FROM branches b JOIN companies c "
                        "ON c.code = b.company_code WHERE b.code = ANY($1::text[]) "
                        "AND b.company_code = $2 AND b.is_active = TRUE "
                        "AND c.is_active = TRUE", branch_codes, company)
                    valid = {branch["code"] for branch in valid_rows}
                    if len(valid) != len(set(branch_codes)):
                        raise ValueError("branch_outside_company_or_inactive")

            company_codes.append(company)
            branches_by_role[company] = branch_codes
            for branch_code in branch_codes:
                if branch_code in roles_by_branch:
                    raise ValueError("branch_role_conflict")
                roles_by_branch[branch_code] = role
    except Exception as error:
        if isinstance(error, CompanyRoleScopeUnavailable):
            raise
        raise CompanyRoleScopeUnavailable(
            str(error) if isinstance(error, ValueError) else "assignment_validation_failed") from error

    return {
        "allowed_branches": sorted(roles_by_branch),
        "branch_roles": roles_by_branch,
        "company_codes": sorted(set(company_codes)),
    }


async def replace_company_role_assignments(conn, pool, user_id: int,
                                           assignments: list[dict]) -> None:
    """Validate and replace all company assignments in the caller's transaction."""
    seen_companies: set[str] = set()
    cleaned: list[tuple[str, str, list[str]]] = []
    for assignment in assignments:
        company_code = assignment["company_code"].strip()
        role = assignment["role"].strip()
        branches = list(dict.fromkeys(assignment.get("branch_codes") or []))
        if company_code in seen_companies:
            raise HTTPException(status_code=400, detail="Perusahaan hanya boleh muncul satu kali.")
        seen_companies.add(company_code)
        company = await pool.fetchrow(
            "SELECT code FROM companies WHERE code = $1 AND is_active = TRUE", company_code)
        if not company:
            raise HTTPException(status_code=400, detail=f"Perusahaan aktif tidak ditemukan: {company_code}.")
        if role == "admin":
            raise HTTPException(status_code=400, detail="Role Admin sistem tidak dapat dipasang sebagai role perusahaan.")
        if role != "user":
            role_exists = await pool.fetchval(
                "SELECT 1 FROM role_registry WHERE role = $1 AND is_active = TRUE", role)
            if not role_exists:
                raise HTTPException(status_code=400, detail=f"Role tidak terdaftar atau nonaktif: {role}.")
        if branches:
            branch_rows = await pool.fetch(
                "SELECT code FROM branches WHERE code = ANY($1::text[]) "
                "AND company_code = $2 AND is_active = TRUE", branches, company_code)
            valid = {row["code"] for row in branch_rows}
            invalid = [code for code in branches if code not in valid]
            if invalid:
                raise HTTPException(status_code=400,
                                    detail=f"Cabang tidak aktif atau bukan milik {company_code}: {', '.join(invalid)}.")
        cleaned.append((company_code, role, branches))

    await conn.execute(
        "INSERT INTO user_company_role_settings (user_id, configured) VALUES ($1, TRUE) "
        "ON CONFLICT (user_id) DO UPDATE SET configured = TRUE, updated_at = CURRENT_TIMESTAMP",
        user_id)
    await conn.execute("DELETE FROM user_company_roles WHERE user_id = $1", user_id)
    for company_code, role, branches in cleaned:
        await conn.execute(
            "INSERT INTO user_company_roles (user_id, company_code, role, branch_codes) "
            "VALUES ($1, $2, $3, $4)", user_id, company_code, role, branches)
