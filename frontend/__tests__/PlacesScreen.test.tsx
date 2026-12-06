// S06 place search (Known issue 83): a name that matches only in another city is never shown silently.
import { fireEvent, screen } from '@testing-library/react-native';
import { useLocalSearchParams } from 'expo-router';

import Places from '@/app/(tabs)/(plan)/places';
import { usePlan } from '@/store/plan';

import { clearClients, mockBackend, renderScreen } from './helpers/app';

jest.mock('expo-router', () => ({
  router: { push: jest.fn(), replace: jest.fn(), back: jest.fn(), canGoBack: () => true },
  useLocalSearchParams: jest.fn(),
}));

const shivajinagarPune = { name: 'Shivajinagar', lat: 18.5308, lon: 73.8475, kind: 'area', city: 'pune' };
const cbs = { name: 'Nashik CBS', lat: 20.0005, lon: 73.7815, kind: 'bus_stand', city: 'nashik' };

const search = async (items: object[]) => {
  mockBackend({
    handle: (r) => (r.path === '/v1/places/suggest' ? { status: 200, body: { items } } : undefined),
  });
  jest.mocked(useLocalSearchParams).mockReturnValue({ target: 'destination' });
  usePlan.getState().pickPlace('origin', { name: 'Nashik Road', lat: 19.9525, lon: 73.8357 });
  await renderScreen(<Places />);
  await fireEvent.changeText(screen.getByTestId('place-search'), 'Shivaji Nagar');
  return screen.findAllByTestId('place-result', {}, { timeout: 3000 });
};

afterEach(() => clearClients());

describe('S06 place search across cities', () => {
  it('says when every match is in another city, and names that city', async () => {
    await search([shivajinagarPune]);
    expect(screen.getByTestId('place-other-city')).toBeTruthy();
    expect(screen.getByText('Nothing found in Nashik. These places are in another city.')).toBeTruthy();
    expect(screen.getByText('Pune')).toBeTruthy();
  });

  it('shows no notice when the city has a match', async () => {
    await search([cbs, shivajinagarPune]);
    expect(screen.queryByTestId('place-other-city')).toBeNull();
  });
});
