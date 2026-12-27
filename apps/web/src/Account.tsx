import { Requests } from './Requests'
import { MyTeams, TeamPage } from './Teams'
import { ContactSettings } from './TeamEditor'
import { Events } from './Events'
import { api } from './api'
import { useEffect, useState } from 'react'
import { degrees } from './eventData'
import { useQuery } from '@tanstack/react-query'
import {
  ChevronRight,
  Orbit,
  Users,
  Inbox,
  ShieldCheck,
  LogOut,
  Sun,
  Moon,
  Search,
  UserRound,
} from 'lucide-react'
import './account.css'

type Config = { demo: boolean; domain: string; cooldown: number }
export type Profile = {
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
type BackButton = {
  onClick: (handler: () => void) => void
  offClick: (handler: () => void) => void
  show: () => void
  hide: () => void
}
function useRoute() {
  const [path, setPath] = useState(location.pathname)
  function navigate(next: string, replace = false) {
    if (replace) history.replaceState(null, '', next)
    else if (next !== path) history.pushState({ inside: true }, '', next)
    setPath(next)
    window.scrollTo(0, 0)
  }
  useEffect(() => {
    function pop() {
      setPath(location.pathname)
      window.scrollTo(0, 0)
    }
    const back = (
      window as Window & { Telegram?: { WebApp?: { BackButton?: BackButton } } }
    ).Telegram?.WebApp?.BackButton
    function goBack() {
      const dialog = document.querySelector('dialog[open]')
      if (dialog)
        dialog.dispatchEvent(new Event('cancel', { cancelable: true }))
      else if (history.state?.inside) history.back()
      else navigate('/', true)
    }
    window.addEventListener('popstate', pop)
    if (path !== '/') {
      back?.onClick(goBack)
      back?.show()
    }
    return () => {
      window.removeEventListener('popstate', pop)
      back?.offClick(goBack)
      back?.hide()
    }
  }, [path])
  return { path, navigate }
}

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
  const { path, navigate } = useRoute()
  const eventId = path.match(/^\/events\/([0-9a-f-]{36})$/i)?.[1] ?? null
  const teamId = path.match(/^\/teams\/([0-9a-f-]{36})$/i)?.[1]
  function go(next: string, replace = false) {
    if (next === '/me' && path !== '/me')
      setReturnPath(teamId || eventId ? path : '/')
    navigate(next, replace)
  }
  const target = path.match(/^\/profiles\/([0-9a-f-]{36})$/i)?.[1]
  const [light, setLight] = useState(false)
  const [returnPath, setReturnPath] = useState('/')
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
  const viewing = !!(target && me?.email)
  useEffect(() => {
    setConfirm(false)
    setSaved(false)
    setPreview(false)
    setError('')
  }, [path])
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
    <main className={light ? 'account light' : 'account'}>
      <header>
        <Orbit aria-hidden /> CU-Around {config?.demo && <small>Демо</small>}
        <button
          className="quiet icon"
          aria-label="Сменить тему"
          onClick={() => setLight(!light)}
        >
          {light ? <Moon size={18} /> : <Sun size={18} />}
        </button>
      </header>
      <section aria-busy={busy}>
        {me?.email && (
          <nav aria-label="Разделы">
            <button
              disabled={busy}
              aria-pressed={path === '/' || !!eventId}
              onClick={() => navigate('/')}
            >
              <Search size={17} />
              Поиск
            </button>
            <button
              disabled={busy}
              aria-pressed={path === '/teams' || !!teamId}
              onClick={() => navigate('/teams')}
            >
              <Users size={17} />
              Мои команды
            </button>
            <button
              disabled={busy}
              aria-pressed={path === '/requests'}
              onClick={() => navigate('/requests')}
            >
              <Inbox size={17} />
              Заявки
            </button>
            <button
              disabled={busy}
              aria-pressed={path === '/me'}
              onClick={() => go('/me')}
            >
              <UserRound size={17} />
              Профиль
            </button>
          </nav>
        )}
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
        ) : teamId ? (
          <TeamPage
            key={teamId}
            id={teamId}
            token={token}
            navigate={go}
            hasProfile={!!me.profile}
          />
        ) : path === '/teams' ? (
          <MyTeams token={token} navigate={go} />
        ) : path === '/requests' ? (
          <Requests token={token} navigate={go} />
        ) : !viewing && path !== '/me' ? (
          <Events
            profile={me.profile}
            id={eventId}
            token={token}
            admin={me.can_publish_events}
            navigate={go}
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
                navigate('/me')
              }}
            >
              Мой профиль
            </button>
          </>
        ) : (
          <>
            <h1>Мой профиль</h1>
            {returnPath !== '/' && (
              <button className="quiet" onClick={() => navigate(returnPath)}>
                {returnPath.startsWith('/teams/')
                  ? 'Вернуться к команде'
                  : 'Вернуться к событию'}
              </button>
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
                Почта видна только вам. При скрытии профиля все активные анкеты
                будут приостановлены. Вы сможете возобновить их вручную. Скрытие
                из поиска не скроет имя и курс от участников вашей команды и
                получателей ваших откликов.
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
                  <p>
                    {profile.visibility === 'hidden'
                      ? 'Профиль скрыт из поиска.'
                      : 'Данные видны только в активных анкетах конкретных мероприятий.'}
                  </p>
                ))}
            </form>
            <ContactSettings token={token} />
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
            {(!me.email || path === '/me') && (
              <button
                className="quiet danger"
                disabled={busy}
                onClick={() => setConfirm(!confirm)}
              >
                {confirm ? 'Отмена' : 'Удалить аккаунт'}
              </button>
            )}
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
