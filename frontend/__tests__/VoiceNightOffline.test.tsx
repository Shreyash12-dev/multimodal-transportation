// S05 in Phase 14: the voice states and transcript correction, night priorities, and the offline hub.
import { onlineManager } from '@tanstack/react-query';
import { act, fireEvent, screen, waitFor } from '@testing-library/react-native';
import { router } from 'expo-router';
import * as Location from 'expo-location';

import clarify from '@mocks/fixtures/final_response_clarify.json';

import PlanScreen from '@/app/(tabs)/(plan)/plan/index';
import Results from '@/app/(tabs)/(plan)/results';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { useTrips } from '@/store/trips';
import type { FinalResponse } from '@/types';

import { clearClients, CONFIG, demoBooking, demoResponse, mockBackend, renderScreen, seedResults, seedTickets, sent, signIn, textRequest } from './helpers/app';

jest.mock('expo-router', () => ({
  router: { push: jest.fn(), replace: jest.fn(), back: jest.fn(), dismissTo: jest.fn(), canGoBack: () => true },
}));

const press = (testID: string) => fireEvent.press(screen.getByTestId(testID));
const spoken = (change: Partial<FinalResponse> = {}): FinalResponse => ({
  ...(clarify as unknown as FinalResponse),
  request_id: 'r_voice001',
  language: 'en',
  clarification_question: 'Where do you want to go?',
  transcript: 'take me to the colour',
  warnings: [],
  ...change,
});

beforeEach(() => {
  jest.clearAllMocks();
  signIn();
  usePrefs.setState({ language: 'en', nightMode: 'auto', maxWalkM: 800 });
  usePlan.getState().reset();
  usePlan.setState({ demoTime: true });
  useTrips.getState().reset();
  jest.mocked(Location.getForegroundPermissionsAsync).mockResolvedValue({ granted: false, status: 'denied' } as never);
});
afterEach(async () => {
  await act(async () => onlineManager.setOnline(true));
  clearClients();
});

describe('voice', () => {
  it('opens the Voice tab with a clear message when voice is off; Chat and Form still work', async () => {
    mockBackend({ config: { voice_enabled: false } });
    await renderScreen(<PlanScreen />);
    await screen.findByTestId('demo-time');
    await press('segment-voice');
    await screen.findByTestId('voice-unavailable');
    expect(screen.getByText('Voice is not available')).toBeTruthy();
    expect(screen.getByText(/Chat and Form work as usual/)).toBeTruthy();
    expect(screen.queryByTestId('voice-button')).toBeNull();
    await press('voice-use-form');
    expect(screen.queryByTestId('voice-unavailable')).toBeNull();
    expect(usePlan.getState().inputType).toBe('form');
    await press('segment-voice');
    await press('voice-use-chat');
    expect(screen.getByTestId('chat-input')).toBeTruthy();
  });

  it('shows the microphone button when voice is on', async () => {
    mockBackend();
    await renderScreen(<PlanScreen />);
    await screen.findByTestId('demo-time');
    await press('segment-voice');
    expect(screen.getByTestId('voice-button')).toBeTruthy();
    expect(screen.queryByTestId('voice-unavailable')).toBeNull();
  });

  it('sends a corrected transcript as a new text request', async () => {
    mockBackend({ plan: (r) => ({ ...demoResponse(), request_id: r.request_id }) });
    usePlan.getState().sent({ ...textRequest(), request_id: 'r_voice001', input_type: 'voice', text: undefined });
    usePlan.getState().answered(spoken());
    await renderScreen(<PlanScreen />);
    await screen.findByTestId('transcript-echo');
    const input = screen.getByTestId('transcript-input');
    expect(input.props.value).toBe('take me to the colour');
    // unchanged words would get the same answer
    expect(screen.getByTestId('transcript-send').props.accessibilityState.disabled).toBe(true);
    await fireEvent.changeText(input, 'take me to the college');
    await press('transcript-send');
    await waitFor(() => expect(router.push).toHaveBeenCalledWith('/results'));
    expect(sent).toHaveLength(1);
    expect(sent[0]).toMatchObject({ input_type: 'text', text: 'take me to the college' });
    expect(sent[0]!.request_id).not.toBe('r_voice001');
    expect(sent[0]).not.toHaveProperty('audio_url');
  });

  it('says when the recording could not be processed', async () => {
    mockBackend();
    usePlan.getState().answered(spoken({ transcript: null, warnings: ['asr_unavailable'] }));
    await renderScreen(<PlanScreen />);
    expect(await screen.findByText('Voice could not be processed. Please type your request.')).toBeTruthy();
    expect(screen.queryByTestId('transcript-echo')).toBeNull();
  });

  it('lets Results open the spoken words as text', async () => {
    mockBackend();
    seedResults(demoResponse({ transcript: 'college by nine' }), {
      ...textRequest(),
      input_type: 'voice',
      text: undefined,
      audio_url: 'http://localhost:8001/media/a',
    });
    await renderScreen(<Results />);
    await press('edit-transcript');
    expect(usePlan.getState()).toMatchObject({ inputType: 'text', text: 'college by nine' });
    expect(router.dismissTo).toHaveBeenCalledWith('/plan');
  });
});

describe('night mode', () => {
  /** 22:00, well after sunset in Pune. */
  const atNight = () => jest.useFakeTimers({ now: new Date('2026-11-12T22:00:00+05:30'), doNotFake: ['setTimeout', 'setInterval', 'setImmediate', 'queueMicrotask', 'nextTick', 'requestAnimationFrame', 'clearTimeout', 'clearInterval', 'clearImmediate', 'performance', 'hrtime', 'cancelAnimationFrame', 'requestIdleCallback', 'cancelIdleCallback'] });
  afterEach(() => jest.useRealTimers());

  it('uses the night priorities after sunset, without sending them', async () => {
    atNight();
    mockBackend();
    usePlan.setState({ demoTime: false });
    await renderScreen(<PlanScreen />);
    await screen.findByTestId('night-toggle');
    expect(screen.getByTestId('night-toggle').props.value).toBe(true);
    expect(screen.getByText('Priorities: Night priorities')).toBeTruthy();
    expect(screen.getByTestId('night-hint')).toBeTruthy();
    // the sheet shows the night profile from /v1/config
    await press('weights-button');
    expect(screen.getByTestId('weight-safety')).toHaveTextContent(`${CONFIG.night_weights!.safety * 100}%`);
    await press('weights-done');
    await fireEvent.changeText(screen.getByTestId('chat-input'), 'college');
    await press('plan-send');
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).not.toHaveProperty('ui_overrides');
  });

  it('can be switched off, which is sent', async () => {
    atNight();
    mockBackend();
    usePlan.setState({ demoTime: false });
    await renderScreen(<PlanScreen />);
    await screen.findByTestId('night-toggle');
    await act(async () => {
      fireEvent(screen.getByTestId('night-toggle'), 'valueChange', false);
    });
    expect(screen.getByText('Priorities')).toBeTruthy();
    await fireEvent.changeText(screen.getByTestId('chat-input'), 'college');
    await press('plan-send');
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]!.ui_overrides).toEqual({ night_mode: false });
  });

  it('shows no toggle in the day unless night mode is saved as On', async () => {
    mockBackend();
    await renderScreen(<PlanScreen />);
    await screen.findByTestId('demo-time');
    expect(screen.queryByTestId('night-toggle')).toBeNull();
    await act(async () => usePrefs.setState({ nightMode: 'on' }));
    expect(screen.getByTestId('night-toggle').props.value).toBe(true);
  });
});

describe('offline hub', () => {
  it('offers the saved tickets and recovers by itself', async () => {
    mockBackend();
    seedTickets(demoBooking());
    await renderScreen(<PlanScreen />);
    await screen.findByTestId('demo-time');
    await act(async () => onlineManager.setOnline(false));
    await press('offline-tickets');
    expect(router.push).toHaveBeenCalledWith('/trips');
    expect(screen.getByTestId('plan-send').props.accessibilityState.disabled).toBe(true);
    await act(async () => onlineManager.setOnline(true));
    expect(screen.queryByTestId('offline')).toBeNull();
    expect(screen.getByTestId('plan-send').props.accessibilityState.disabled).toBe(false);
  });
});
