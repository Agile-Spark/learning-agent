import eslintPluginBetterTailwindcss from 'eslint-plugin-better-tailwindcss';
import { defineConfig, nextjs } from '@hyperse/eslint-config-hyperse';

export default defineConfig(
  [
    ...nextjs,
    {
      extends: [eslintPluginBetterTailwindcss.configs.correctness],
      settings: {
        'better-tailwindcss': {
          entryPoint: './src/themes/globals.css',
        },
      },
    },
    {
      rules: {
        '@typescript-eslint/no-explicit-any': 'off',
        '@typescript-eslint/no-empty-object-type': 'off',
        'sonarjs/no-duplicate-string': 'off',
        'sonarjs/prefer-read-only-props': 'off',
        'sonarjs/cognitive-complexity': 'off',
        'sonarjs/no-commented-code': 'off',
        'sonarjs/pseudo-random': 'off',
        '@next/next/no-img-element': 'off',
        '@typescript-eslint/triple-slash-reference': 'off',
        '@eslint-react/dom-no-dangerously-set-innerhtml': 'off',
        '@eslint-react/no-array-index-key': 'off',
        '@eslint-react/no-children-for-each': 'off',
        '@eslint-react/no-children-to-array': 'off',
        '@eslint-react/no-clone-element': 'off',
        'better-tailwindcss/no-unknown-classes': [
          'error',
          {
            ignore: [
              '^la-',
              '^(?:app-layout|navbar|resizable|sheet|sidebar)(?:(?:__|--)[\\w-]*)?$',
            ],
          },
        ],
        'no-restricted-imports': [
          'error',
          {
            patterns: ['@hyperse-portal/*/*'],
          },
        ],
      },
    },
    {
      files: ['src/components/**/*.styles.ts'],
      rules: {
        // These files name BEM classes from themes/chat, not Tailwind utilities.
        'better-tailwindcss/no-unknown-classes': 'off',
      },
    },
  ],
  [
    '**/.docs/**',
    '**/.heroui-docs/**',
    '**/.next-docs/**',
    '**/.turbo/**',
    '**/.claude/**',
    'e2e/**',
    'playwright.config.ts',
    'test-results/**',
    'playwright-report/**',
  ]
);
