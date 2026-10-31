export function sortableHeaderPresentation(className='',columnKey,sortConfig) {
  const classes=className.split(/\s+/).filter(Boolean);
  const sizing=token=>/^(?:w|min-w|max-w)-/.test(token);
  return {
    headerClass:classes.filter(sizing).join(' '),
    buttonClass:classes.filter(token=>!sizing(token)).join(' '),
    align:classes.includes('text-center') ? 'text-center' : 'text-left',
    ariaSort:sortConfig?.key===columnKey ? sortConfig.direction==='asc' ? 'ascending' : 'descending' : 'none',
  };
}
