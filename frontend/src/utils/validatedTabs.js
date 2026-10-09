/** A verified query may legitimately return zero rows. Keep that scope visible. */
export function validatedTabs(answer) {
  if (!answer.is_multi_tab || !Array.isArray(answer.tabs)) return [];
  return answer.tabs.filter((tab) => !tab.error
    && Array.isArray(tab.columns) && tab.columns.length > 0
    && Array.isArray(tab.rows));
}
