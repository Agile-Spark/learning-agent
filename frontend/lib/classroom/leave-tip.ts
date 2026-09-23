const LEAVE_TIP_KEY = 'la_classroom_leave_tip_seen';

/** IX: first leave while active — one-shot tip; never blocks navigation. */
export function shouldShowLeaveTip(): boolean {
  if (typeof window === 'undefined') {
    return false;
  }
  try {
    return window.sessionStorage.getItem(LEAVE_TIP_KEY) !== '1';
  } catch {
    return true;
  }
}

export function markLeaveTipSeen(): void {
  if (typeof window === 'undefined') {
    return;
  }
  try {
    window.sessionStorage.setItem(LEAVE_TIP_KEY, '1');
  } catch {
    // ignore quota / private mode
  }
}
