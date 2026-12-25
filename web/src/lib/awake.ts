/*
  A phone that nobody touches locks its screen after half a minute, and its browser then drops the connection: a fix
  would be lost, and with it one of the week's results. So the screen stays on until what this gives back is called.
*/
export function stayAwake() {
  let lock: WakeLockSentinel | undefined
  let over = false
  const ask = async () => {
    if (document.visibilityState !== 'visible') return
    const got = await navigator.wakeLock?.request('screen').catch(() => undefined) // a low battery may refuse it
    if (over) void got?.release()
    else lock = got
  }
  void ask()
  document.addEventListener('visibilitychange', ask) // a page that was hidden has lost it
  return () => {
    over = true
    document.removeEventListener('visibilitychange', ask)
    void lock?.release()
  }
}
