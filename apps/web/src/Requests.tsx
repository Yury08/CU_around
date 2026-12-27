import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from './api'
import { field, type Page, type Participant } from './eventData'
import { Pager, Retry, Sheet, pageSize, useAction, usePrivate } from './EventUI'
import type { TeamDetail, TeamRequest, TeamView } from './teamData'

const statuses = {
  pending: 'Ждёт ответа',
  accepted: 'Принято',
  rejected: 'Отклонено',
  withdrawn: 'Отозвано',
  expired: 'Уже не действует',
}

function RequestCard({
  token,
  navigate,
  item,
  showTeam,
  done,
}: TeamView & {
  item: TeamRequest
  showTeam: boolean
  done?: () => void
}) {
  const { busy, run, error } = useAction()
  const client = useQueryClient()
  const application = item.direction === 'application'
  const captain = item.incoming === application
  function respond(action: 'accept' | 'reject' | 'withdraw') {
    void run(async () => {
      try {
        await api(
          '/requests/' + item.id + '/' + action,
          token,
          undefined,
          'POST',
        )
        done?.()
      } finally {
        await client.invalidateQueries({ queryKey: ['events'] })
      }
    })
  }
  return (
    <article>
      <small>
        {item.incoming ? 'Входящие' : 'Исходящие'} ·{' '}
        {application ? 'Отклик' : 'Приглашение'}
      </small>
      <h3>
        {captain ? item.candidate_name : item.team_name} · {item.role}
      </h3>
      {item.comment && <p className="multiline">{item.comment}</p>}
      <strong className="theme">{statuses[item.status]}</strong>
      {item.status === 'pending' &&
        (item.incoming ? (
          <>
            <small>
              Принятие сразу меняет состав. Разрешённые в профиле контакты
              станут доступны участникам команды.
            </small>
            <div className="pair">
              <button disabled={busy} onClick={() => respond('accept')}>
                Принять
              </button>
              <button
                disabled={busy}
                className="quiet"
                onClick={() => respond('reject')}
              >
                Отклонить
              </button>
            </div>
          </>
        ) : (
          <button
            disabled={busy}
            className="quiet"
            onClick={() => respond('withdraw')}
          >
            Отозвать
          </button>
        ))}
      {error && <p role="alert">{error}</p>}
      {showTeam && (
        <button
          className="quiet"
          onClick={() => navigate('/teams/' + item.team_id)}
        >
          {captain ? 'Команда · ' + item.team_name : 'Открыть команду'}
        </button>
      )}
    </article>
  )
}

export function Requests({
  token,
  navigate,
  teamId,
}: TeamView & { teamId?: string }) {
  const [offset, setOffset] = useState(0)
  const params = new URLSearchParams({
    limit: String(pageSize),
    offset: String(offset),
  })
  if (teamId) params.set('team_id', teamId)
  const result = usePrivate<Page<TeamRequest>>(token, '/me/requests?' + params)
  const page = result.data
  return (
    <>
      {teamId ? <h2>Заявки</h2> : <h1>Отклики и приглашения</h1>}
      {result.isError ? (
        <Retry retry={result.refetch} />
      ) : !page ? (
        <p role="status">Загружаем заявки…</p>
      ) : (
        <>
          {!page.total && <p>Пока нет откликов и приглашений.</p>}
          {page.items.map((item) => (
            <RequestCard
              key={item.id}
              token={token}
              navigate={navigate}
              item={item}
              showTeam={!teamId}
            />
          ))}
          <Pager total={page.total} offset={offset} change={setOffset} />
        </>
      )}
    </>
  )
}

type Candidate = Pick<Participant, 'id' | 'name'>
type FormProps = TeamView & {
  team: TeamDetail
  candidate?: Candidate
  close: () => void
  sent?: () => void
}

function Proposal({
  token,
  team,
  candidate,
  navigate,
  close,
  sent,
}: FormProps) {
  const client = useQueryClient()
  const { busy, run, error } = useAction()
  const [existing, setExisting] = useState<TeamRequest>()
  if (existing)
    return (
      <>
        <p>Уже есть встречное предложение. Можно его принять или отклонить.</p>
        <RequestCard
          item={existing}
          token={token}
          navigate={navigate}
          showTeam={false}
          key={existing.id}
          done={() => {
            close()
            navigate('/teams/' + team.id)
          }}
        />
        <button onClick={close}>Готово</button>
      </>
    )
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        const form = new FormData(e.currentTarget)
        void run(async () => {
          try {
            const result = await api<TeamRequest>(
              '/teams/' + team.id + '/requests',
              token,
              {
                role: field(form, 'role'),
                comment: field(form, 'comment'),
                candidate_id: candidate?.id,
              },
            )
            if (result.incoming) setExisting(result)
            else {
              close()
              sent?.()
              if (candidate) navigate('/teams/' + team.id)
            }
          } finally {
            await client.invalidateQueries({ queryKey: ['events'] })
          }
        })
      }}
    >
      <label>
        Роль в команде
        <select name="role" required>
          {[...new Set(team.roles)].map((role) => (
            <option key={role}>{role}</option>
          ))}
        </select>
      </label>
      <label>
        Комментарий
        <textarea name="comment" rows={3} maxLength={300} />
      </label>
      <small>
        Не указывайте контакты. После вступления участники команды увидят имя,
        курс, роль и контакт Telegram, если он открыт в профиле.
      </small>
      {error && <p role="alert">{error}</p>}
      <button disabled={busy || !team.recruitment_open}>
        {candidate ? 'Отправить приглашение' : 'Отправить отклик'}
      </button>
    </form>
  )
}

export function Apply(props: FormProps & { hasProfile: boolean }) {
  return (
    <Sheet title={'Отклик · ' + props.team.name} close={props.close}>
      {props.hasProfile ? (
        <Proposal {...props} />
      ) : (
        <>
          <p>
            Для отклика заполните имя, ступень и курс. Публиковать анкету не
            обязательно.
          </p>
          <button onClick={() => props.navigate('/me')}>
            Перейти в профиль
          </button>
        </>
      )}
    </Sheet>
  )
}

export function Invite({
  token,
  navigate,
  candidate,
  eventId,
  close,
}: TeamView & {
  candidate: Candidate
  eventId: string
  close: () => void
}) {
  const [offset, setOffset] = useState(0)
  const [id, setId] = useState('')
  const result = usePrivate<Page<TeamDetail>>(
    token,
    '/me/teams?limit=' + pageSize + '&offset=' + offset,
  )
  const page = result.data
  const teams = page?.items.filter(
    (t) =>
      t.event_id === eventId &&
      t.is_captain &&
      t.recruitment_open &&
      !t.archived,
  )
  const team = id ? teams?.find((t) => t.id === id) : teams?.[0]
  return (
    <Sheet title={'Пригласить · ' + candidate.name} close={close}>
      {result.isError ? (
        <Retry retry={result.refetch} />
      ) : !page || !teams ? (
        <p role="status">Ищем ваши команды…</p>
      ) : (
        <>
          {teams.length ? (
            <label>
              Команда
              <select
                value={team?.id ?? ''}
                onChange={(e) => setId(e.target.value)}
              >
                {!team && <option value="">Выберите команду</option>}
                {teams.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <p>
              Для приглашения нужно быть капитаном с открытым набором на этом
              событии. На этой странице подходящих команд нет.
            </p>
          )}
          <Pager
            total={page.total}
            offset={offset}
            change={(next) => {
              setId('')
              setOffset(next)
            }}
          />
          {team && (
            <Proposal
              key={team.id}
              token={token}
              navigate={navigate}
              team={team}
              candidate={candidate}
              close={close}
            />
          )}
        </>
      )}
    </Sheet>
  )
}
