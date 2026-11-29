// The plan being built and answered: chips, the request sent, the last response, the chosen journey.
import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';

import type { FinalResponse, InputType, OrchestratorInput, PlaceValue, Weights } from '@/types';
import type { ChipValues } from '@/utils/request';
import { storage } from '@/utils/storage';

export type PickTarget = 'origin' | 'destination';
const MAX_RECENT = 6;

interface PlanState {
  inputType: InputType;
  text: string;
  /** null = "My location". */
  origin: PlaceValue | null;
  destination: PlaceValue | null;
  /** The destination that swapping made out of "My location", so swapping back restores it. */
  myStandIn: PlaceValue | null;
  chips: ChipValues;
  /** Weights from the sliders for this plan; null = the sliders were not used. */
  sliderWeights: Weights | null;
  /** Night toggle; null = not touched. */
  nightOverride: boolean | null;
  /** Developer switch: send the fixed acceptance-demo time as now. */
  demoTime: boolean;
  currentRequest: OrchestratorInput | null;
  /** The answer to the latest request, whatever its status. */
  lastResponse: FinalResponse | null;
  /** The latest answer with routes: what Results shows, kept through later questions, errors and restarts. */
  lastResults: FinalResponse | null;
  selectedJourneyId: string | null;
  recentPlaces: PlaceValue[];

  setInputType: (inputType: InputType) => void;
  setText: (text: string) => void;
  pickPlace: (target: PickTarget, place: PlaceValue | null) => void;
  /** Exchange start and destination; `myPlace` stands in for "My location" when it becomes the destination. */
  swapPlaces: (myPlace: PlaceValue) => void;
  setChips: (chips: Partial<ChipValues>) => void;
  setSliderWeights: (weights: Weights | null) => void;
  setNightOverride: (night: boolean | null) => void;
  setDemoTime: (demoTime: boolean) => void;
  sent: (request: OrchestratorInput) => void;
  answered: (response: FinalResponse) => void;
  /** Drop the question and start a new request. */
  dismissClarify: () => void;
  selectJourney: (journeyId: string | null) => void;
  reset: () => void;
}

const EMPTY = {
  inputType: 'text' as InputType,
  text: '',
  origin: null,
  destination: null,
  myStandIn: null,
  chips: {} as ChipValues,
  sliderWeights: null,
  nightOverride: null,
  currentRequest: null,
  lastResponse: null,
  lastResults: null,
  selectedJourneyId: null,
};

const samePlace = (a: PlaceValue, b: PlaceValue) => a.lat === b.lat && a.lon === b.lon;

export const usePlan = create<PlanState>()(
  persist(
    (set) => ({
      ...EMPTY,
      demoTime: false,
      recentPlaces: [],
      setInputType: (inputType) => set({ inputType }),
      setText: (text) => set({ text }),
      pickPlace: (target, place) =>
        set((s) => ({
          [target]: place,
          recentPlaces: place
            ? [place, ...s.recentPlaces.filter((p) => !samePlace(p, place))].slice(0, MAX_RECENT)
            : s.recentPlaces,
        })),
      swapPlaces: (myPlace) =>
        set((s) => {
          if (s.origin === null && s.destination === null) return {};
          const mine = s.origin === null;
          return {
            origin: s.destination !== null && s.destination === s.myStandIn ? null : s.destination,
            destination: s.origin ?? myPlace,
            myStandIn: mine ? myPlace : null,
          };
        }),
      setChips: (chips) => set((s) => ({ chips: { ...s.chips, ...chips } })),
      setSliderWeights: (sliderWeights) => set({ sliderWeights }),
      setNightOverride: (nightOverride) => set({ nightOverride }),
      setDemoTime: (demoTime) => set({ demoTime }),
      sent: (currentRequest) => set({ currentRequest }),
      answered: (response) =>
        set({
          lastResponse: response,
          selectedJourneyId: null,
          ...(response.status === 'ok' ? { lastResults: response } : {}),
        }),
      dismissClarify: () =>
        set((s) => (s.lastResponse?.status === 'clarify' ? { lastResponse: null, currentRequest: null } : {})),
      selectJourney: (selectedJourneyId) => set({ selectedJourneyId }),
      reset: () => set({ ...EMPTY, recentPlaces: [] }),
    }),
    {
      name: 'travel.plan',
      version: 1,
      storage: createJSONStorage(() => storage),
      // Only what must survive a restart or be shown offline.
      partialize: (s) => ({ lastResults: s.lastResults, recentPlaces: s.recentPlaces }),
    },
  ),
);

/** The request_id a clarification answer must reuse, if a question is open. */
export function openClarification(s: Pick<PlanState, 'lastResponse'>): FinalResponse | null {
  return s.lastResponse?.status === 'clarify' ? s.lastResponse : null;
}
