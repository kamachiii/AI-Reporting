export function paginate(items, page, pageSize) {
  if (!Array.isArray(items)) throw new TypeError('items must be an array');
  if (!Number.isInteger(pageSize) || pageSize < 1) throw new RangeError('pageSize must be a positive integer');

  const totalItems = items.length;
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const currentPage = Math.min(Math.max(Number.isInteger(page) ? page : 1, 1), totalPages);
  const start = (currentPage - 1) * pageSize;

  return {
    page: currentPage,
    totalPages,
    totalItems,
    items: items.slice(start, start + pageSize),
  };
}
