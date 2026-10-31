export function initialBranchSelection(value) {
  const branch_codes=[...new Set(value.branch_codes?.length ? value.branch_codes : value.branch_code ? [value.branch_code] : [])];
  return {company_code:value.company_code || '',branch_codes,mode:branch_codes.length ? 'custom' : 'all'};
}

export function selectBranchCompany(selection,code,options) {
  const allowed=new Set(options.filter(row=>!code || row.company_code===code).map(row=>row.branch_code));
  return {...selection,company_code:code,branch_codes:selection.branch_codes.filter(value=>allowed.has(value))};
}

export function toggleBranchSelection(selection,code) {
  return {...selection,mode:'custom',branch_codes:selection.branch_codes.includes(code)
    ? selection.branch_codes.filter(value=>value!==code) : [...selection.branch_codes,code]};
}

export function canApplyBranchSelection(selection) {
  return selection.mode==='all' || selection.branch_codes.length>0;
}

export function branchSelectionValue(selection) {
  return {company_code:selection.company_code,branch_codes:selection.mode==='all' ? [] : selection.branch_codes};
}
