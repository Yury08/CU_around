export async function api<T>(
  path: string,
  token = '',
  body?: unknown,
  method = body ? 'POST' : 'GET',
): Promise<T> {
  const res = await fetch('/api/v1' + path, {
    method,
    cache: 'no-store',
    signal: AbortSignal.timeout(10000),
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: 'Bearer ' + token } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    throw new Error(
      data?.detail?.message ?? 'Сервер недоступен. Повторите попытку.',
    )
  }
  return res.status === 204 ? (undefined as T) : res.json()
}
