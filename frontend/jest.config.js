const expo = require('jest-expo/jest-preset');

// FlashList ships ES modules: let Babel transform it like the Expo packages.
const [packages, ...others] = expo.transformIgnorePatterns;

/** @type {import('jest').Config} */
module.exports = {
  preset: 'jest-expo',
  setupFiles: ['./jest.setup.js', '@shopify/flash-list/jestSetup'],
  transformIgnorePatterns: [packages.replace('(?!(', '(?!(@shopify/flash-list|'), ...others],
  testMatch: ['<rootDir>/__tests__/**/*.test.ts?(x)'],
  moduleNameMapper: {
    '^@/(.*)$': '<rootDir>/src/$1',
    '^@mocks/(.*)$': '<rootDir>/mocks/$1',
  },
  testTimeout: 30000,
};
