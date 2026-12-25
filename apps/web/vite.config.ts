export default {
  server: {
    host: '127.0.0.1',
    proxy: { '^/health$': 'http://127.0.0.1:8000' },
  },
}
