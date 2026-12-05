// S16: saved settings, About, Log out, and Delete my data with its confirmation.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { onlineManager } from '@tanstack/react-query';
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react-native';

import Profile from '@/app/(tabs)/profile';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { useSession } from '@/store/session';
import { useTrips } from '@/store/trips';
import { SAVE_DELAY_MS } from '@/hooks/useSavePreferences';
import { formatDistance } from '@/utils/format';

import { callsTo, clearClients, demoBooking, mockBackend, renderScreen, seedResults, seedTickets, unnamedControls } from './helpers/app';

const press = (testID: string) => fireEvent.press(screen.getByTestId(testID));
const open = async () => {
  await renderScreen(<Profile />);
  await screen.findByTestId('travel-settings');
};
const pause = () => act(async () => new Promise<void>((done) => setTimeout(done, SAVE_DELAY_MS + 100)));
const saves = () => callsTo('PUT /v1/me/preferences').map((c) => c.body);

beforeEach(() => {
  mockBackend();
  seedResults();
  seedTickets(demoBooking());
  useTrips.getState().markStars('b_test0001', 4);
  usePrefs.setState({
    language: 'en',
    units: 'metric',
    maxWalkM: 800,
    consentAt: '2026-11-01T10:00:00+05:30',
    setupUserId: 'u_demo',
  });
});
afterEach(async () => {
  await act(async () => onlineManager.setOnline(true));
  clearClients();
});

describe('Delete my data', () => {
  it('asks first: nothing is sent until the dialog is confirmed', async () => {
    await open();
    expect(screen.queryByTestId('delete-dialog')).toBeNull();
    await press('delete-data');
    const dialog = within(screen.getByTestId('delete-dialog'));
    expect(dialog.getByText('Delete all your data?')).toBeTruthy();
    expect(dialog.getByText(/cannot be undone/)).toBeTruthy();
    expect(dialog.getByText(/stored without your identity/)).toBeTruthy();
    expect(callsTo('DELETE /v1/me')).toHaveLength(0);
    expect(unnamedControls()).toEqual([]);
  });

  it('does nothing when cancelled', async () => {
    await open();
    await press('delete-data');
    await press('delete-cancel');
    expect(screen.queryByTestId('delete-dialog')).toBeNull();
    expect(callsTo('DELETE /v1/me')).toHaveLength(0);
    expect(useSession.getState().session).not.toBeNull();
    expect(Object.keys(useTrips.getState().tickets)).toHaveLength(1);
  });

  it('deletes on the server, then everything on the phone, and signs out', async () => {
    await open();
    await press('delete-data');
    await press('delete-confirm');
    await waitFor(() => expect(useSession.getState().session).toBeNull());
    expect(callsTo('DELETE /v1/me')).toHaveLength(1);
    // the account is gone with its tokens: there is nothing left to revoke
    expect(callsTo('POST /v1/auth/logout')).toHaveLength(0);
    expect(useTrips.getState()).toMatchObject({ tickets: {}, alerts: {}, feedback: {} });
    expect(usePlan.getState()).toMatchObject({ lastResults: null, recentPlaces: [], destination: null });
    // consent is withdrawn: the app starts again at the consent screen
    expect(usePrefs.getState()).toMatchObject({ consentAt: null, setupUserId: null });
    await waitFor(async () => expect(await AsyncStorage.getItem('travel.trips')).not.toContain('TKT|'));
  });

  it('keeps everything when the server did not delete', async () => {
    mockBackend({ handle: (r) => (r.method === 'DELETE' ? { status: 500, body: null } : undefined) });
    await open();
    await press('delete-data');
    await press('delete-confirm');
    await screen.findByTestId('delete-error');
    expect(screen.getByText('Your data was not deleted. Try again.')).toBeTruthy();
    expect(useSession.getState().session).not.toBeNull();
    expect(Object.keys(useTrips.getState().tickets)).toHaveLength(1);
    expect(usePrefs.getState().consentAt).not.toBeNull();
  });

  it('cannot be confirmed without internet', async () => {
    await open();
    await press('delete-data');
    await act(async () => onlineManager.setOnline(false));
    expect(screen.getByTestId('delete-confirm').props.accessibilityState.disabled).toBe(true);
    await press('delete-confirm');
    expect(callsTo('DELETE /v1/me')).toHaveLength(0);
  });
});

describe('S16 settings', () => {
  it('saves a change with the whole preferences and leaves the saved places alone', async () => {
    await open();
    await act(async () => {
      fireEvent(screen.getByTestId('voice-replies'), 'valueChange', false);
    });
    await pause();
    expect(saves()).toHaveLength(1);
    expect(Object.keys(saves()[0] as object).sort()).toEqual([
      'language',
      'max_walk_m',
      'night_mode',
      'voice_replies',
      'weights',
    ]);
    expect(saves()[0]).toMatchObject({ voice_replies: false, language: 'en' });
  });

  it('sends quick walking-limit taps once', async () => {
    await open();
    const before = usePrefs.getState().maxWalkM;
    await press('stepper-plus');
    await press('stepper-plus');
    await press('stepper-plus');
    expect(saves()).toHaveLength(0);
    await pause();
    expect(saves()).toHaveLength(1);
    expect(saves()[0]).toMatchObject({ max_walk_m: before + 300 });
  });

  it('saves priorities chosen in the sheet', async () => {
    await open();
    await press('saved-weights');
    await press('preset-cheapest');
    await press('weights-done');
    await pause();
    expect(saves()[0]).toMatchObject({ weights: { cost: 0.4 } });
  });

  it('changes the language at once and saves it', async () => {
    await open();
    await press('segment-mr');
    expect(screen.getByText('माझा डेटा हटवा')).toBeTruthy();
    await pause();
    expect(saves()[0]).toMatchObject({ language: 'mr' });
  });

  it('keeps units on the phone', async () => {
    await open();
    await press('segment-imperial');
    await pause();
    expect(saves()).toHaveLength(0);
    expect(usePrefs.getState().units).toBe('imperial');
    expect(formatDistance(800, 'en', 'imperial')).toBe('0.5 mi');
    expect([formatDistance(30, 'en', 'imperial'), formatDistance(1609, 'mr', 'imperial')]).toEqual([
      '98 ft',
      '१ मैल',
    ]);
  });

  it('locks server settings without internet but not the language', async () => {
    await open();
    await act(async () => onlineManager.setOnline(false));
    expect(screen.getByTestId('offline')).toBeTruthy();
    expect(screen.getByTestId('stepper-plus').props.accessibilityState.disabled).toBe(true);
    await press('segment-hi');
    expect(usePrefs.getState().language).toBe('hi');
    await pause();
    expect(saves()).toHaveLength(0);
  });

  it('says what is estimated, that tickets are demo, and what was agreed to', async () => {
    await open();
    const about = within(screen.getByTestId('about'));
    expect(about.getByText(/Safety, crowd, seat chance.*estimates/)).toBeTruthy();
    expect(about.getByText(/no ticket is valid for travel/)).toBeTruthy();
    expect(about.getByText(/Voice recordings are deleted after 24 hours/)).toBeTruthy();
    // DPDP notice: what is shared, how long it is kept, and where to complain
    expect(about.getByText(/Other services get only what a job needs/)).toBeTruthy();
    expect(about.getByText(/trip requests 90 days/)).toBeTruthy();
    expect(about.getByText(/write to contact@example\.com; .*Data Protection Board of India/)).toBeTruthy();
    expect(about.getByText('You agreed on 1 Nov 2026.')).toBeTruthy();
    expect(about.getByText(/Open-Meteo\.com/)).toBeTruthy();
  });

  it('logs out without deleting anything on the server', async () => {
    await open();
    await press('logout');
    await waitFor(() => expect(useSession.getState().session).toBeNull());
    expect(callsTo('DELETE /v1/me')).toHaveLength(0);
    expect(useTrips.getState().tickets).toEqual({});
    expect(usePrefs.getState().consentAt).not.toBeNull();
    // the server is told to revoke this phone's refresh token
    expect(callsTo('POST /v1/auth/logout').map((c) => c.body)).toEqual([{ refresh_token: 'b' }]);
  });

  it('logs out even when the server cannot be told', async () => {
    mockBackend({
      handle: (r) => (r.path === '/v1/auth/logout' ? { status: 500, body: null } : undefined),
    });
    await open();
    await press('logout');
    await waitFor(() => expect(useSession.getState().session).toBeNull());
  });
});
