/** Restore the same content anchor even if the browser already adjusted scroll. */
export function historyScrollTarget(previousTop,previousHeight,nextHeight) {
  return Math.max(0,previousTop+nextHeight-previousHeight);
}
