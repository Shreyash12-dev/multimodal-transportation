// EAS build profiles (docs/DEPLOY.md): a preview or production build must point at a deployed https API.
import config from '../app.config';
import eas from '../eas.json';

const build = () => config({ config: {} } as never);
const saved = { ...process.env };
afterEach(() => {
  process.env = { ...saved };
});

describe('EAS builds', () => {
  it('has the development, preview and production profiles', () => {
    expect(eas.build.development.developmentClient).toBe(true);
    expect(eas.build.preview.android.buildType).toBe('apk');
    expect(eas.build.production.android.buildType).toBe('app-bundle');
    for (const [name, profile] of Object.entries(eas.build)) expect(profile.environment).toBe(name);
  });

  it.each(['preview', 'production'])('refuses a %s build without a public API', (profile) => {
    process.env.EAS_BUILD_PROFILE = profile;
    for (const url of ['', 'http://192.168.1.2:8001', 'https://', 'localhost']) {
      process.env.API_BASE_URL = url;
      expect(build).toThrow(/API_BASE_URL must be the deployed https/);
    }
    process.env.API_BASE_URL = 'https://api.example.com';
    expect(build().extra?.apiBaseUrl).toBe('https://api.example.com');
    process.env.USE_MOCKS = 'true';
    expect(build).toThrow(/USE_MOCKS/);
  });

  it('gives mock and real builds separate Metro caches', () => {
    const cacheKey = (useMocks: string) => {
      process.env.USE_MOCKS = useMocks;
      let version = '';
      jest.isolateModules(() => {
        version = jest.requireActual<{ cacheVersion: string }>('../metro.config').cacheVersion;
      });
      return version;
    };
    expect(cacheKey('true')).toContain('USE_MOCKS=true');
    expect(cacheKey('true')).not.toBe(cacheKey(''));
  });

  it('leaves development builds and the dev server free', () => {
    process.env.API_BASE_URL = '';
    for (const profile of ['development', undefined]) {
      if (profile) process.env.EAS_BUILD_PROFILE = profile;
      else delete process.env.EAS_BUILD_PROFILE;
      expect(build).not.toThrow();
    }
  });
});
