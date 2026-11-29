// https://docs.expo.dev/guides/using-eslint/
const { defineConfig, globalIgnores } = require('eslint/config');
const expo = require('eslint-config-expo/flat');

module.exports = defineConfig([
  globalIgnores(['dist/*', '.expo/*', 'node_modules/*', 'src/types/generated/*']),
  expo,
  {
    // Design rules (CLAUDE.md): text, fields, sheets, switches and touchables come from the UI kit.
    files: ['src/**/*.{ts,tsx}'],
    ignores: ['src/components/ui/**', 'src/maps/**'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          paths: [
            {
              name: 'react-native',
              importNames: ['Text', 'TextInput', 'Modal', 'Pressable', 'Switch', 'Button', 'TouchableOpacity'],
              message: 'Use src/components/ui (add to the kit if something is missing).',
            },
            { name: '@expo/vector-icons', message: 'Use Icon from src/components/ui.' },
            { name: '@react-native-community/slider', message: 'Use SliderRow from src/components/ui.' },
          ],
        },
      ],
    },
  },
  {
    files: ['scripts/**/*.js', '*.config.js'],
    languageOptions: { globals: { __dirname: 'readonly', require: 'readonly', process: 'readonly' } },
  },
  {
    files: ['**/__tests__/**', 'jest.setup.js'],
    languageOptions: { globals: { jest: 'readonly' } },
  },
]);
