import { Events } from './Events'
import { api } from './api'
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ChevronRight, Orbit, ShieldCheck, LogOut } from 'lucide-react'
import './account.css'

type Config = { demo: boolean; domain: string; cooldown: number }
type Profile = {
  name: string
  degree: 'bachelor' | 'master'
  course: number
  bio: string
  visibility: 'event' | 'students' | 'hidden'
}
type Me = {
  can_publish_events: boolean
  id: string
  email: string | null
  profile: Profile | null
}
type Card = Pick<Profile, 'name' | 'degree' | 'course' | 'bio'>
const degrees = { bachelor: 'Бакалавриат', master: 'Магистратура' }
const modes = {
  event: 'Только при поиске на событии',
  students: 'Всем подтверждённым студентам',
  hidden: 'Скрыт из поиска',
}
const aliases = {
  student: 'Студент',
  captain: 'Капитан',
  admin: 'Администратор',
}
const empty: Profile = {
  name: '',
  degree: 'bachelor',
  course: 1,
  visibility: 'event',
  bio: '',
}
const target = location.pathname.match(/^\/profiles\/([0-9a-f-]{36})$/i)?.[1]

function Summary({ card }: { card: Card }) {
  return (
    <div className="summary">
      <strong>{card.name}</strong>
      <p>
        {degrees[card.degree]} · {card.course} курс
      </p>
      {card.bio && <p>{card.bio}</p>}
    </div>
  )
}

export function Account() {
  const {
    data: config,
    isError,
    refetch,
  } = useQuery({
    queryKey: ['config'],
    queryFn: () => api<Config>('/auth/config'),
    retry: false,
  })
  const [eventId, setEventId] = useState<string | null>(
    () => location.pathname.match(/^\/events\/([0-9a-f-]{36})$/i)?.[1] ?? null,
  )
  const [creating, setCreating] = useState(false)
  function navigateEvent(id: string | null) {
    history.replaceState(null, '', id ? '/events/' + id : '/')
    setEventId(id)
    setCreating(false)
    setError('')
  }
  const [token, setToken] = useState('')
  const [me, setMe] = useState<Me | null>(null)
  const [profile, setProfile] = useState<Profile>(empty)
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const [preview, setPreview] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [showTarget, setShowTarget] = useState(!!target)
  const viewing = !!(showTarget && target && me?.email)
  const other = useQuery({
    queryKey: ['card', target, me?.id],
    enabled: viewing,
    queryFn: () => api<Card>('/profiles/' + target, token),
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: 'always',
    refetchInterval: 15000,
  })
  async function run(action: () => Promise<void>) {
    setError('')
    setBusy(true)
    setSaved(false)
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
  async function load(key: string) {
    const user = await api<Me>('/me', key)
    setMe(user)
    setToken(key)
    setProfile(user.profile ?? empty)
  }
  async function login(alias?: string) {
    const init_data = new URLSearchParams(location.hash.slice(1)).get(
      'tgWebAppData',
    )
    if (!alias && !init_data)
      throw new Error('Откройте приложение из Telegram.')
    const result = await api<{ token: string }>(
      alias ? '/auth/demo' : '/auth/telegram',
      '',
      alias ? { alias } : { init_data },
    )
    await load(result.token)
  }
  async function send() {
    await api('/auth/email', token, { email })
    setSent(true)
    setCode('')
  }
  async function verify() {
    await api('/auth/verify', token, { email, code })
    setCode('')
    await load(token)
  }
  async function leave(remove = false) {
    try {
      await api(
        remove ? '/me' : '/auth/logout',
        token,
        undefined,
        remove ? 'DELETE' : 'POST',
      )
    } finally {
      if (!remove) location.replace('/')
    }
    if (remove) location.replace('/')
  }
  function change(patch: Partial<Profile>) {
    setProfile({ ...profile, ...patch })
    setSaved(false)
    setPreview(false)
  }
  return (
    <main className="account">
      <header>
        <Orbit aria-hidden /> CU-Around {config?.demo && <small>Демо</small>}
      </header>
      <section aria-busy={busy}>
        {isError ? (
          <>
            <h1>Нет связи с сервером</h1>
            <button onClick={() => void refetch()}>Повторить</button>
          </>
        ) : !config ? (
          <p>Подключаемся…</p>
        ) : !me ? (
          <>
            <h1>Вход в CU-Around</h1>
            {config.demo ? (
              <>
                <p>
                  Выберите тестовый аккаунт. Его данные доступны всем, кто
                  использует это демо.
                </p>
                {Object.entries(aliases).map(([id, label]) => (
                  <button
                    className="alias"
                    key={id}
                    disabled={busy}
                    onClick={() => void run(() => login(id))}
                  >
                    {label}
                    <ChevronRight size={20} />
                  </button>
                ))}
              </>
            ) : (
              <button disabled={busy} onClick={() => void run(() => login())}>
                Войти через Telegram
              </button>
            )}
          </>
        ) : !me.email ? (
          <>
            <h1>Подтвердите почту</h1>
            <p>
              Для локальной проверки используйте вымышленный адрес. Письмо
              останется в Mailpit.
            </p>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                void run(sent ? verify : send)
              }}
            >
              <label>
                Почта университета
                <input
                  required
                  type="email"
                  autoComplete="off"
                  placeholder={'name@' + config.domain}
                  value={email}
                  readOnly={sent}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </label>
              <small>Домен @{config.domain}</small>
              {sent && (
                <>
                  <label>
                    Код из Mailpit
                    <input
                      required
                      inputMode="numeric"
                      autoComplete="one-time-code"
                      pattern="[0-9]{6}"
                      maxLength={6}
                      value={code}
                      onChange={(e) => setCode(e.target.value)}
                    />
                  </label>
                  <small>
                    Повторная отправка через {config.cooldown} с. Новый код
                    отменяет предыдущий.
                  </small>
                </>
              )}
              <button disabled={busy}>
                {sent ? 'Подтвердить' : 'Получить код'}
              </button>
              {sent && (
                <>
                  <button
                    type="button"
                    className="quiet"
                    disabled={busy}
                    onClick={() => void run(send)}
                  >
                    Отправить ещё раз
                  </button>
                  <button
                    type="button"
                    className="quiet"
                    onClick={() => {
                      setSent(false)
                      setCode('')
                      setError('')
                    }}
                  >
                    Изменить адрес
                  </button>
                </>
              )}
            </form>
          </>
        ) : eventId || creating ? (
          <Events
            key={eventId ?? 'new'}
            id={eventId}
            token={token}
            admin={me.can_publish_events}
            navigate={navigateEvent}
          />
        ) : viewing ? (
          <>
            <h1>Профиль студента</h1>
            {other.isError ? (
              <p>Профиль недоступен</p>
            ) : other.data ? (
              <Summary card={other.data} />
            ) : (
              <p>Загружаем…</p>
            )}
            <button
              onClick={() => {
                history.replaceState(null, '', '/')
                setShowTarget(false)
              }}
            >
              Мой профиль
            </button>
          </>
        ) : (
          <>
            <h1>Мой профиль</h1>
            {me.can_publish_events && (
              <button onClick={() => setCreating(true)}>Создать событие</button>
            )}
            <small>
              <ShieldCheck size={16} /> {me.email}
            </small>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                void run(async () => {
                  await api('/me', token, profile, 'PUT')
                  await load(token)
                  setSaved(true)
                })
              }}
            >
              <label>
                Имя
                <input
                  required
                  maxLength={64}
                  value={profile.name}
                  onChange={(e) => change({ name: e.target.value })}
                />
              </label>
              <label>
                Ступень
                <select
                  value={profile.degree}
                  onChange={(e) =>
                    change({
                      degree: e.target.value as Profile['degree'],
                      course: 1,
                    })
                  }
                >
                  {Object.entries(degrees).map(([id, label]) => (
                    <option key={id} value={id}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Курс
                <select
                  value={profile.course}
                  onChange={(e) => change({ course: Number(e.target.value) })}
                >
                  {(profile.degree === 'master' ? [1, 2] : [1, 2, 3]).map(
                    (n) => (
                      <option key={n}>{n}</option>
                    ),
                  )}
                </select>
              </label>
              <label>
                О себе
                <textarea
                  maxLength={400}
                  rows={3}
                  value={profile.bio}
                  onChange={(e) => change({ bio: e.target.value })}
                />
              </label>
              <label>
                Кто видит профиль
                <select
                  value={profile.visibility}
                  onChange={(e) =>
                    change({
                      visibility: e.target.value as Profile['visibility'],
                    })
                  }
                >
                  {Object.entries(modes).map(([id, label]) => (
                    <option key={id} value={id}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <small>
                Почта видна только вам. Скрытие из поиска не скроет имя и курс
                от участников вашей команды и получателей ваших откликов.
              </small>
              <button disabled={busy || !profile.name.trim()}>Сохранить</button>
              {saved && <p role="status">Изменения сохранены</p>}
              <button
                type="button"
                className="quiet"
                onClick={() => setPreview(!preview)}
              >
                Как видят другие
              </button>
              {preview &&
                (profile.visibility === 'students' ? (
                  <Summary card={profile} />
                ) : (
                  <p>Вне активного поиска профиль недоступен.</p>
                ))}
            </form>
          </>
        )}
        {error && <p role="alert">{error}</p>}
        {me && (
          <div className="actions">
            <button
              className="quiet"
              disabled={busy}
              onClick={() => void run(() => leave())}
            >
              <LogOut size={17} />
              Выйти
            </button>
            <button
              className="quiet danger"
              disabled={busy}
              onClick={() => setConfirm(!confirm)}
            >
              {confirm ? 'Отмена' : 'Удалить аккаунт'}
            </button>
          </div>
        )}
        {confirm && (
          <>
            <p>Профиль и все сеансы будут удалены без восстановления.</p>
            <button disabled={busy} onClick={() => void run(() => leave(true))}>
              Подтвердить удаление
            </button>
          </>
        )}
      </section>
      <footer>
        <a href="/health-check" target="_blank" rel="noreferrer">
          Проверить связь с сервером
        </a>
      </footer>
    </main>
  )
}
