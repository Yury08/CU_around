import assert from 'node:assert/strict'
import { test } from 'node:test'
import { checkHealth } from './health.ts'

test('Запрашивает /health без кэша и возвращает только статус', async () => {
  const result = await checkHealth(new AbortController().signal, async (url, options) => {
    assert.equal(url, '/health')
    assert.equal(options?.cache, 'no-store')
    assert.ok(options?.signal instanceof AbortSignal)
    return Response.json({ status: 'ok', extra: 'unexpected' })
  })
  assert.deepEqual(result, { status: 'ok' })
})

test('503 с unavailable означает отказ зависимости', async () => {
  const result = await checkHealth(new AbortController().signal, async () =>
    Response.json({ status: 'unavailable' }, { status: 503 }),
  )
  assert.deepEqual(result, { status: 'unavailable' })
})

test('Ошибка прокси, неверный JSON и противоречивые статусы не дают ложного успеха', async () => {
  for (const response of [
    new Response('<html>Bad gateway</html>', { status: 502 }),
    new Response(''),
    Response.json(null),
    Response.json({ status: 'unavailable' }),
    Response.json({ status: 'ok' }, { status: 503 }),
  ]) {
    await assert.rejects(checkHealth(new AbortController().signal, async () => response))
  }
})

test('Отмена запроса передаётся в fetch', async () => {
  const controller = new AbortController()
  const pending = checkHealth(controller.signal, async (_, options) => {
    controller.abort()
    options?.signal?.throwIfAborted()
    return Response.json({ status: 'ok' })
  })
  await assert.rejects(pending, { name: 'AbortError' })
})
