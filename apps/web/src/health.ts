import type { HealthOk, HealthUnavailable } from './health-types'

export async function checkHealth(
  signal: AbortSignal,
  request: typeof fetch = fetch,
): Promise<HealthOk | HealthUnavailable> {
  const response = await request('/health', {
    cache: 'no-store',
    signal: AbortSignal.any([signal, AbortSignal.timeout(5000)]),
  })
  const body: unknown = await response.json()
  if (typeof body === 'object' && body !== null && 'status' in body) {
    if (response.status === 200 && body.status === 'ok') return { status: 'ok' }
    if (response.status === 503 && body.status === 'unavailable') return { status: 'unavailable' }
  }
  throw new Error('Неожиданный ответ API')
}
