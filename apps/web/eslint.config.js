import js from '@eslint/js'
import tseslint from 'typescript-eslint'

export default [
  { ignores: ['dist/**', 'build/**'] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
]
