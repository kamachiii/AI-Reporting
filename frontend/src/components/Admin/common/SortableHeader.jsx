import {sortableHeaderPresentation} from '../../../utils/sortableHeader';

export default function SortableHeader({children,className='',columnKey,sortConfig,onClick}) {
  const style=sortableHeaderPresentation(className,columnKey,sortConfig);
  return <th scope="col" aria-sort={style.ariaSort} className={style.headerClass}>
    <button type="button" onClick={onClick}
      className={`block w-full whitespace-nowrap rounded-sm transition-colors hover:bg-surface-card hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary/50 ${style.align} ${style.buttonClass}`}>
      {children}
    </button>
  </th>;
}
