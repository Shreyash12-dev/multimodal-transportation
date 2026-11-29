import { formatDistance, formatInr, formatMinutes, formatTime, localDigits } from '@/utils/format';
import { atClock, DEMO_NOW, newRequestId, nowIso, parseClock, toIstIso } from '@/utils/time';
import { isNight } from '@/utils/sun';

describe('money', () => {
  it('shows ₹ and ~ only for estimates', () => {
    expect(formatInr(35, 'en')).toBe('₹35');
    expect(formatInr(121.6, 'en', true)).toBe('~₹122');
  });
  it('groups the Indian way and uses Devanagari digits in hi and mr', () => {
    expect(formatInr(1200, 'en')).toBe('₹1,200');
    expect(formatInr(123456, 'en')).toBe('₹1,23,456');
    expect(formatInr(35, 'hi')).toBe('₹३५');
    expect(formatInr(35, 'mr', true)).toBe('~₹३५');
  });
});

describe('distance and duration', () => {
  it('switches from metres to km', () => {
    expect(formatDistance(450.4, 'en')).toBe('450 m');
    expect(formatDistance(1000, 'en')).toBe('1 km');
    expect(formatDistance(1250, 'en')).toBe('1.3 km');
    expect(formatDistance(450, 'mr')).toBe('४५० मी');
    expect(formatDistance(18600, 'hi')).toBe('१८.६ किमी');
  });
  it('formats minutes and hours', () => {
    expect(formatMinutes(46, 'en')).toBe('46 min');
    expect(formatMinutes(65, 'en')).toBe('1 h 5 min');
    expect(formatMinutes(120, 'en')).toBe('2 h');
    expect(formatMinutes(46, 'hi')).toBe('४६ मिनट');
    expect(formatMinutes(46, 'mr')).toBe('४६ मिनिटे');
  });
  it('converts digits only for hi and mr', () => {
    expect(localDigits('Bus 125', 'en')).toBe('Bus 125');
    expect(localDigits('125', 'mr')).toBe('१२५');
  });
});

describe('IST times', () => {
  it('formats per language from the ISO text, whatever the device time zone', () => {
    expect(formatTime('2026-11-10T08:35:00+05:30', 'en')).toBe('8:35 AM');
    expect(formatTime('2026-11-10T00:05:00+05:30', 'en')).toBe('12:05 AM');
    expect(formatTime('2026-11-10T12:00:00+05:30', 'en')).toBe('12:00 PM');
    expect(formatTime('2026-11-10T08:35:00+05:30', 'hi')).toBe('सुबह ८:३५');
    expect(formatTime('2026-11-10T08:35:00+05:30', 'mr')).toBe('सकाळी ८:३५');
    expect(formatTime('14:10', 'hi')).toBe('दोपहर २:१०');
    expect(formatTime('18:00', 'mr')).toBe('संध्याकाळी ६:००');
    expect(formatTime('22:15', 'mr')).toBe('रात्री १०:१५');
  });

  it('writes now with +05:30', () => {
    expect(toIstIso(new Date('2026-11-10T02:10:00Z'))).toBe('2026-11-10T07:40:00+05:30');
    expect(toIstIso(new Date('2026-12-31T20:00:00Z'))).toBe('2027-01-01T01:30:00+05:30');
    expect(nowIso(true)).toBe(DEMO_NOW);
    expect(nowIso(false, () => new Date('2026-11-10T02:10:30Z'))).toBe('2026-11-10T07:40:30+05:30');
  });

  it('parses typed clock times', () => {
    expect(parseClock('9:00')).toBe('09:00');
    expect(parseClock('09.30')).toBe('09:30');
    expect(parseClock('930')).toBe('09:30');
    expect(parseClock('9')).toBe('09:00');
    expect(parseClock('24:00')).toBeNull();
    expect(parseClock('9:75')).toBeNull();
    expect(parseClock('soon')).toBeNull();
  });

  it('puts a clock time on the right day', () => {
    expect(atClock(DEMO_NOW, '09:00', true)).toBe('2026-11-10T09:00:00+05:30');
    expect(atClock(DEMO_NOW, '07:00', true)).toBe('2026-11-11T07:00:00+05:30');
    expect(atClock(DEMO_NOW, '07:00')).toBe('2026-11-10T07:00:00+05:30');
  });

  it('creates request ids as r_ plus 8 characters', () => {
    const ids = new Set(Array.from({ length: 200 }, () => newRequestId()));
    expect(ids.size).toBe(200);
    ids.forEach((id) => expect(id).toMatch(/^r_[a-z0-9]{8}$/));
  });

  it('knows night in Pune (sunset 10 Nov about 17:58, as the backend)', () => {
    const at = (clock: string) => isNight(`2026-11-10T${clock}:00+05:30`, 18.5204, 73.8567);
    expect(at('06:30')).toBe(true);
    expect(at('06:45')).toBe(false);
    expect(at('17:50')).toBe(false);
    expect(at('18:05')).toBe(true);
  });
});
