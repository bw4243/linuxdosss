module.exports = {
  root: true,
  env: { browser: true, es2020: true },
  extends: [
    'eslint:recommended',
    'plugin:react-hooks/recommended',
  ],
  ignorePatterns: ['dist', '.eslintrc.cjs'],
  parser: '@typescript-eslint/parser',
  plugins: ['react-refresh'],
  rules: {
    // TypeScript's compiler handles type-only globals and unused symbols.
    // The base ESLint rules do not understand TS type positions and produce
    // false positives for DOM types such as RequestInit.
    'no-undef': 'off',
    'no-unused-vars': 'off',
    'react-refresh/only-export-components': 'off',
  },
  overrides: [
    {
      files: ['*.ts', '*.tsx'],
      parserOptions: {
        ecmaVersion: 'latest',
        sourceType: 'module',
      },
    },
  ],
};
