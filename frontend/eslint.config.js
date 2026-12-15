import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import { defineConfig, globalIgnores } from 'eslint/config'

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{js,jsx}'],
    extends: [
      js.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      globals: globals.browser,
      parserOptions: { ecmaFeatures: { jsx: true } },
    },
    rules: {
      // Error yang bisa memutihkan layar tetap ERROR (diblokir di CI):
      // no-undef, no-unused-vars, react-hooks/rules-of-hooks, dsb.

      // catch (e) yang parameternya tak dipakai adalah pola normal di
      // handler async frontend -> jangan dilaporkan.
      // ignoreRestSiblings: pola destructure-untuk-membuang-field
      // (const { password, ...rest } = form) juga disengaja.
      'no-unused-vars': ['error', { caughtErrors: 'none', ignoreRestSiblings: true }],

      // Aturan react-hooks v6 yang dulu diturunkan jadi warning; kini semuanya error karena kode sudah bersih.
      // Jangan menurunkannya lagi: perbaiki kodenya (state turunan dihitung saat render, bukan lewat effect).
      'react-hooks/set-state-in-effect': 'error',
      'react-hooks/static-components': 'error',
      'react-hooks/immutability': 'error',
      'react-hooks/globals': 'error',
      'react-hooks/refs': 'error',
    },
  },
  {
    // Komponen tidak memanggil backend langsung: data dan aksi lewat hook use*.js (lihat README, "Pola data").
    files: ['src/**/*.jsx'],
    rules: {
      'no-restricted-imports': ['error', {
        patterns: [{
          group: ['**/services/api', '**/services/api.js', '**/services/endpoint/*'],
          message: 'Komponen .jsx tidak boleh mengimpor services/api. Pakai hook use*.js di sebelah fitur atau di src/hooks.',
        }],
      }],
    },
  },
])
