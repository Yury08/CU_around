import { useState } from 'react'
import { ArrowLeft, ChevronRight, Copy, Share2, Users } from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from './api'
import { degrees, moscow, type Page } from './eventData'
import {
  Link,
  Pager,
  Retry,
  Sheet,
  pageSize,
  useAction,
  usePrivate,
} from './EventUI'
import { Apply, Requests } from './Requests'
import { TeamEditor } from './TeamEditor'
import {
  chatLink,
  roster,
  shareText,
  type Member,
  type TeamDetail,
  type TeamView,
} from './teamData'

export function MyTeams({ token, navigate }: TeamView) {
  const [offset, setOffset] = useState(0)
  const result = usePrivate<Page<TeamDetail>>(
    token,
    '/me/teams?limit=' + pageSize + '&offset=' + offset,
  )
  const page = result.data
  return (
    <>
      <h1>Мои команды</h1>
      {result.isError ? (
        <Retry retry={result.refetch} />
      ) : !page ? (
        <p role="status">Загружаем команды…</p>
      ) : (
        <>
          {!page.total && (
            <>
              <p>
                Пока нет команд. Найдите мероприятие, чтобы откликнуться или
                собрать свой состав.
              </p>
              <button onClick={() => navigate('/')}>Найти мероприятие</button>
            </>
          )}
          {[false, true].map((archived) => {
            const teams = page.items.filter((t) => t.archived === archived)
            if (!teams.length) return null
            return (
              <div key={String(archived)}>
                {archived && <h2>Архив</h2>}
                {teams.map((t) => (
                  <article key={t.id}>
                    <small>{t.event_title}</small>
                    <h2>
                      <button
                        className="card-title"
                        onClick={() => navigate('/teams/' + t.id)}
                      >
                        {t.name} · {t.filled}/{t.capacity}
                        <ChevronRight aria-hidden />
                      </button>
                    </h2>
                    {!archived && (
                      <strong className="theme">
                        {t.is_captain ? 'Капитан' : 'Участник'} ·{' '}
                        {t.ready ? 'Состав готов' : 'Собираем состав'}
                      </strong>
                    )}
                    {t.recruitment_open && <p>Ищем · {t.roles.join(', ')}</p>}
                    {t.needs_review && (
                      <p className="danger">Сверьте состав у организатора</p>
                    )}
                  </article>
                ))}
              </div>
            )
          })}
          <Pager total={page.total} offset={offset} change={setOffset} />
        </>
      )}
    </>
  )
}

function CopyText({
  value,
  share = false,
}: {
  value: string
  share?: boolean
}) {
  const [fallback, setFallback] = useState(false)
  const [copied, setCopied] = useState(false)
  async function copy() {
    setCopied(false)
    if (share && navigator.share) {
      try {
        await navigator.share({ text: value })
        return
      } catch (e) {
        if (e instanceof DOMException && e.name === 'AbortError') return
      }
    }
    try {
      await navigator.clipboard.writeText(value)
      setCopied(true)
    } catch {
      setFallback(true)
    }
  }
  return (
    <>
      <button className="quiet" onClick={() => void copy()}>
        {share ? <Share2 size={17} /> : <Copy size={17} />}
        {share ? 'Поделиться набором' : 'Скопировать состав'}
      </button>
      {copied && <small role="status">Скопировано</small>}
      {fallback && (
        <label>
          Скопируйте текст вручную
          <textarea
            readOnly
            rows={5}
            value={value}
            onFocus={(e) => e.currentTarget.select()}
          />
        </label>
      )}
    </>
  )
}

type Action =
  | { kind: 'leave' | 'disband' }
  | { kind: 'remove' | 'transfer'; member: Member }

const confirmation = {
  leave: ['Выйти из команды?', 'Подтвердить выход'],
  disband: ['Распустить команду?', 'Подтвердить роспуск'],
  transfer: ['Передать капитанство?', 'Подтвердить передачу'],
  remove: ['Исключить участника?', 'Подтвердить исключение'],
}

function Members({
  team,
  confirm,
}: {
  team: TeamDetail
  confirm: (action: Action) => void
}) {
  const chat = chatLink(team.chat_url)
  return (
    <>
      <h2>Участники</h2>
      {chat && (
        <a target="_blank" rel="noopener noreferrer" href={chat}>
          Чат команды в Telegram
        </a>
      )}
      {team.members.map((member) => (
        <article key={member.id}>
          <h3>{member.name}</h3>
          <strong className="theme">
            {member.captain && 'Капитан · '}
            {member.role}
          </strong>
          <small>
            {degrees[member.degree]} · {member.course} курс
          </small>
          {member.username && /^[A-Za-z0-9_]+$/.test(member.username) ? (
            <a
              href={'https://t.me/' + member.username}
              target="_blank"
              rel="noopener noreferrer"
            >
              @{member.username}
            </a>
          ) : (
            <small>Контакт недоступен</small>
          )}
          {!team.archived && team.is_captain && !member.captain && (
            <div className="controls">
              <button
                className="quiet"
                onClick={() => confirm({ kind: 'transfer', member })}
              >
                Передать капитанство
              </button>
              <button
                className="quiet danger"
                onClick={() => confirm({ kind: 'remove', member })}
              >
                Исключить
              </button>
            </div>
          )}
        </article>
      ))}
      <small>
        Управляйте своим именем Telegram и доступом к нему в профиле. Доставка
        сообщений зависит от настроек Telegram.
      </small>
      {team.archived ? null : team.is_captain ? (
        <button
          className="quiet danger"
          onClick={() => confirm({ kind: 'disband' })}
        >
          Распустить команду
        </button>
      ) : (
        <button
          className="quiet danger"
          onClick={() => confirm({ kind: 'leave' })}
        >
          Выйти из команды
        </button>
      )}
    </>
  )
}

function Registration({ team, token }: { team: TeamDetail; token: string }) {
  const client = useQueryClient()
  const { busy, run, error } = useAction()
  const expired =
    !!team.registration_deadline &&
    Date.parse(team.registration_deadline) <= Date.now()
  return (
    <article>
      <h2>{team.ready ? 'Состав готов' : 'Проверка состава'}</h2>
      {team.issues.map((issue) => (
        <p key={issue}>{issue}</p>
      ))}
      <small>
        Команду регистрирует капитан у организатора. Отметка капитана не
        подтверждает регистрацию официально.
      </small>
      {team.registration_deadline && (
        <p>Регистрация до {moscow(team.registration_deadline)}</p>
      )}
      {team.registered && (
        <strong className="theme">Капитан отметил регистрацию</strong>
      )}
      {team.needs_review && (
        <p className="danger">
          Состав изменился. Повторно проверьте данные у организатора.
        </p>
      )}
      {team.ready && team.is_captain && (
        <>
          <CopyText value={roster(team)} />
          <Link url={team.registration_url}>Регистрация у организатора</Link>
          {expired ? (
            <small>Срок регистрации истёк</small>
          ) : (
            (!team.registered || team.needs_review) && (
              <button
                disabled={busy}
                onClick={() =>
                  void run(async () => {
                    try {
                      await api(
                        '/teams/' + team.id + '/register',
                        token,
                        undefined,
                        'POST',
                      )
                    } finally {
                      await client.invalidateQueries({ queryKey: ['events'] })
                    }
                  })
                }
              >
                Я зарегистрировал команду
              </button>
            )
          )}
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </article>
  )
}

export function TeamPage({
  id,
  token,
  navigate,
  hasProfile,
}: TeamView & { id: string; hasProfile: boolean }) {
  const result = usePrivate<TeamDetail>(token, '/teams/' + id)
  const client = useQueryClient()
  const team = result.data
  const [action, setAction] = useState<Action>()
  const [editing, setEditing] = useState(false)
  const [applying, setApplying] = useState(false)
  const [sent, setSent] = useState(false)
  const { run, busy, error } = useAction()
  async function execute(choice: Action) {
    const body =
      'member' in choice
        ? { user_id: choice.member.id }
        : choice.kind === 'disband'
          ? { confirm: true }
          : undefined
    try {
      await api('/teams/' + id + '/' + choice.kind, token, body, 'POST')
      setAction(undefined)
      if (choice.kind === 'leave' || choice.kind === 'disband')
        navigate('/teams')
    } finally {
      await client.invalidateQueries({ queryKey: ['events'] })
    }
  }
  if (result.isError)
    return (
      <>
        <h1>Команда недоступна</h1>
        <p>Место могли занять или набор уже закрыт.</p>
        <Retry retry={result.refetch} />
        <button onClick={() => navigate('/')}>Найти другие команды</button>
      </>
    )
  if (!team) return <p role="status">Загружаем команду…</p>
  const active = !team.archived
  return (
    <>
      <button
        className="quiet back"
        onClick={() => navigate(active ? '/events/' + team.event_id : '/teams')}
      >
        <ArrowLeft size={17} />
        {active ? 'К событию' : 'Мои команды'}
      </button>
      <small>{team.event_title}</small>
      <h1>{team.name}</h1>
      <p className="multiline">{team.idea}</p>
      <p>
        <Users size={16} /> Состав · {team.filled}/{team.capacity} · минимум{' '}
        {team.min_size}
      </p>
      {team.recruitment_open ? (
        <>
          <strong className="theme">Ищут · {team.roles.join(', ')}</strong>
          {team.deadline && <small>Набор до {moscow(team.deadline)}</small>}
        </>
      ) : (
        <strong>{team.archived ? 'В архиве' : 'Набор закрыт'}</strong>
      )}
      <p>Цель · {team.goal}</p>
      {!!team.skills.length && <small>{team.skills.join(' · ')}</small>}
      {team.hours && <small>{team.hours} ч в неделю</small>}
      {team.description && <p className="multiline">{team.description}</p>}
      <Link url={team.logo_url}>Логотип команды</Link>
      {team.is_captain &&
        active &&
        (!team.deadline || Date.parse(team.deadline) > Date.now()) && (
          <>
            <button onClick={() => setEditing(true)}>
              Редактировать команду
            </button>
            {editing && (
              <TeamEditor
                token={token}
                navigate={navigate}
                team={team}
                hasProfile={hasProfile}
                eventId={team.event_id}
                capacity={team.capacity}
                close={() => setEditing(false)}
              />
            )}
          </>
        )}
      {team.recruitment_open && active && (
        <>
          {!team.is_member && (
            <button
              onClick={() => {
                setSent(false)
                setApplying(true)
              }}
            >
              Откликнуться
            </button>
          )}
          {sent && !team.is_member && (
            <p role="status">Отклик в списке заявок</p>
          )}
          {applying && (
            <Apply
              sent={() => setSent(true)}
              team={team}
              token={token}
              navigate={navigate}
              hasProfile={hasProfile}
              close={() => setApplying(false)}
            />
          )}
          <CopyText share value={shareText(team, location.origin)} />
        </>
      )}
      {team.is_member && active && <Registration token={token} team={team} />}
      {active && (team.is_captain || !team.is_member) && (
        <Requests token={token} navigate={navigate} teamId={team.id} />
      )}
      {team.is_member && <Members team={team} confirm={setAction} />}
      {action && (
        <Sheet
          title={confirmation[action.kind][0]}
          busy={busy}
          close={() => setAction(undefined)}
        >
          {'member' in action && (
            <p>
              {action.member.name} · {action.member.role}
            </p>
          )}
          {action.kind === 'transfer' && (
            <p>Управление составом и заявками перейдёт новому капитану.</p>
          )}
          {action.kind === 'disband' && (
            <p>
              Команда перейдёт в архив. Все участники потеряют доступ к чату в
              приложении.
            </p>
          )}
          {action.kind === 'leave' && (
            <p>Вы потеряете доступ к контактам этой команды.</p>
          )}
          {team.registered && (
            <p className="danger">Проверьте изменения у организатора.</p>
          )}
          {error && <p role="alert">{error}</p>}
          <button
            disabled={busy}
            onClick={() => void run(() => execute(action))}
          >
            {confirmation[action.kind][1]}
          </button>
        </Sheet>
      )}
    </>
  )
}
