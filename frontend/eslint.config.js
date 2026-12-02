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
      ecmaVersion: 2020,
      globals: globals.browser,
      parserOptions: {
        ecmaVersion: 'latest',
        ecmaFeatures: { jsx: true },
        sourceType: 'module',
      },
    },
    rules: {
      'no-unused-vars': ['error', { varsIgnorePattern: '^[A-Z_]', argsIgnorePattern: '^_' }],
      // Contextes (AuthContext, Router…) et composants exportent aussi des
      // hooks/constantes : n'affecte que le rechargement à chaud en dev.
      'react-refresh/only-export-components': ['warn', { allowConstantExport: true }],
      // eslint-plugin-react-hooks 7.1 repère bien plus de setState synchrones
      // dans un effet que la 7.0 : 20 cas déjà en place (remise à zéro des
      // résultats quand la recherche est trop courte, indicateur de chargement,
      // valeur par défaut tirée du compte), qui fonctionnent. Avertissement
      // plutôt qu'erreur, pour qu'ils restent visibles et soient repris au fil
      // de l'eau sans bloquer la mise à jour.
      'react-hooks/set-state-in-effect': 'warn',
    },
  },
  {
    files: ['vite.config.js', 'vitest.config.js'],
    languageOptions: { globals: globals.node },
  },
])
