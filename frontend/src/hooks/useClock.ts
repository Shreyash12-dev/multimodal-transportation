// The app's "now" as an ISO +05:30 time, kept fresh. With the developer's demo time on, it stands still at
// the acceptance-demo time, like the requests the app sends.
import { useEffect, useState } from 'react';

import { usePlan } from '@/store/plan';
import { nowIso } from '@/utils/time';

export const CLOCK_MS = 15_000;

export function useClock(everyMs: number = CLOCK_MS): string {
  const demoTime = usePlan((s) => s.demoTime);
  const [now, setNow] = useState(() => nowIso(false));
  useEffect(() => {
    const tick = () => setNow(nowIso(false));
    tick();
    const timer = setInterval(tick, everyMs);
    return () => clearInterval(timer);
  }, [everyMs]);
  return demoTime ? nowIso(true) : now;
}
