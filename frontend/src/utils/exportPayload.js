// Audited downloads identify the server snapshot. Browser rows and SQL are
// presentation state and must not become a replacement source for that report.
export function buildExportPayload({ branchCode, question, tabName, tabId, rows, columns, sql, tabs, queryId, conversationId }) {
  const payload = { branch_code: branchCode };
  if (queryId) {
    payload.query_id = queryId;
    if (conversationId) payload.conversation_id = conversationId;
    if (tabs?.length) {
      payload.tabs = tabs.map((tab) => tab.id != null
        ? { id: tab.id }
        : { tab_name: tab.tab_name || tab.title || tab.label });
    } else if (tabId) {
      payload.tab_id = tabId;
    } else if (tabName) {
      payload.tab_name = tabName;
    }
    return payload;
  }
  return { ...payload, question, tab_name: tabName, rows: rows || [], columns: columns || [],
    ...(sql ? { sql } : {}), ...(tabs?.length ? { tabs } : {}) };
}
