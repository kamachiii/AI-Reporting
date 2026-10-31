export function shouldBlockKbNavigation({ currentLocation, nextLocation, editorState }) {
  return currentLocation?.pathname === '/admin/basis-pengetahuan'
    && nextLocation?.pathname !== currentLocation.pathname
    && Boolean(editorState?.dirty || editorState?.busy || editorState?.editing);
}
