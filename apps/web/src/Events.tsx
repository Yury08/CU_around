import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from './api'

type EventCard = {
  id: string
  title: string
  theme: string
  description: string
  min_size: number
  max_size: number
  recruitment_deadline: string | null
}

type Props = {
  token: string
  admin: boolean
  id: string | null
  navigate: (id: string | null) => void
}

export function Events({ token, admin, id, navigate }: Props) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const { data, isError } = useQuery({
    queryKey: ['event', id],
    enabled: !!id,
    queryFn: () => api<EventCard>('/events/' + id, token),
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: 'always',
  })
  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (e) {
      setError(
        e instanceof Error && e.name === 'Error'
          ? e.message
          : 'Проверьте соединение и повторите попытку.',
      )
    } finally {
      setBusy(false)
    }
  }
  async function publish(form: FormData) {
    const deadline = form.get('deadline')
    const result = await api<EventCard>('/events', token, {
      title: form.get('title'),
      theme: form.get('theme'),
      description: form.get('description'),
      min_size: Number(form.get('min')),
      max_size: Number(form.get('max')),
      recruitment_deadline: deadline ? deadline + ':00+03:00' : null,
    })
    navigate(result.id)
  }
  const deadline = data?.recruitment_deadline
  return (
    <>
      {id ? (
        isError ? (
          <h1>Событие недоступно</h1>
        ) : !data ? (
          <p>Загружаем событие…</p>
        ) : (
          <>
            <h1>{data.title}</h1>
            <div className="summary">
              <strong>{data.theme}</strong>
              <p>
                Участников в команде ·{' '}
                {data.min_size === data.max_size
                  ? data.min_size
                  : data.min_size + '–' + data.max_size}
              </p>
              {deadline && (
                <p>
                  Набор до{' '}
                  {new Date(deadline).toLocaleString('ru-RU', {
                    timeZone: 'Europe/Moscow',
                    dateStyle: 'long',
                    timeStyle: 'short',
                  })}{' '}
                  МСК
                </p>
              )}
            </div>
            <p style={{ whiteSpace: 'pre-wrap' }}>{data.description}</p>
            <label>
              Ссылка на событие
              <input
                readOnly
                onFocus={(e) => e.target.select()}
                value={location.origin + '/events/' + data.id}
              />
            </label>
            {admin && (
              <>
                <button
                  className="quiet danger"
                  disabled={busy}
                  onClick={() => setConfirm(!confirm)}
                >
                  {confirm ? 'Отмена' : 'В архив'}
                </button>
                {confirm && (
                  <>
                    <p>
                      После архивации ссылка перестанет открываться у студентов.
                    </p>
                    <button
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          await api(
                            '/events/' + id + '/archive',
                            token,
                            undefined,
                            'POST',
                          )
                          navigate(null)
                        })
                      }
                    >
                      Подтвердить архивацию
                    </button>
                  </>
                )}
              </>
            )}
          </>
        )
      ) : (
        admin && (
          <>
            <h1>Новое событие</h1>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                const form = new FormData(e.currentTarget)
                void run(() => publish(form))
              }}
            >
              <label>
                Название
                <input name="title" required maxLength={120} />
              </label>
              <label>
                Тема
                <input name="theme" required maxLength={160} />
              </label>
              <label>
                Описание
                <textarea
                  name="description"
                  rows={4}
                  required
                  maxLength={2000}
                />
              </label>
              <label>
                Минимум участников
                <input
                  name="min"
                  type="number"
                  defaultValue="4"
                  min="1"
                  required
                />
              </label>
              <label>
                Максимум участников
                <input
                  name="max"
                  type="number"
                  defaultValue="5"
                  min="1"
                  required
                />
              </label>
              <label>
                Окончание набора (МСК)
                <input type="datetime-local" name="deadline" />
              </label>
              <small>
                После публикации событие доступно по ссылке подтверждённым
                студентам.
              </small>
              <button disabled={busy}>Опубликовать</button>
            </form>
          </>
        )
      )}
      {error && <p role="alert">{error}</p>}
      <button className="quiet" disabled={busy} onClick={() => navigate(null)}>
        Мой профиль
      </button>
    </>
  )
}
