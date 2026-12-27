import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { SlidersHorizontal } from 'lucide-react'
import type { Profile } from './Account'
import {
  degrees,
  emptyFilters,
  field,
  moscow,
  searchParams,
  statusLabel,
  tags,
  type EventCard,
  type Filters,
  type Page,
  type Participant,
  type Team,
} from './eventData'
import {
  Link,
  Pager,
  Retry,
  Search,
  Sheet,
  pageSize,
  useListState,
  usePrivate,
} from './EventUI'
import { Invite } from './Requests'
import { TeamEditor } from './TeamEditor'
import type { Navigate } from './teamData'
import { SearchEditor } from './SearchEditor'

function FilterSheet({
  filters,
  close,
  apply,
  teams,
}: {
  filters: Filters
  close: () => void
  apply: (f: Filters) => void
  teams: boolean
}) {
  const [degree, setDegree] = useState(filters.degree)
  const [error, setError] = useState('')
  return (
    <Sheet title="Фильтры" close={close}>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          const form = new FormData(e.currentTarget)
          try {
            apply({
              role: field(form, 'role'),
              skill: tags(field(form, 'skill')).join(', '),
              goal: field(form, 'goal'),
              hours: field(form, 'hours'),
              course: field(form, 'course'),
              degree,
            })
          } catch {
            setError('Укажите до 12 навыков по 48 символов.')
          }
        }}
      >
        <label>
          Роль
          <input
            name="role"
            maxLength={48}
            defaultValue={filters.role}
            placeholder="Backend"
          />
        </label>
        <label>
          Навыки
          <input
            name="skill"
            defaultValue={filters.skill}
            placeholder="Python, SQL"
          />
        </label>
        <label>
          Цель участия
          <input
            name="goal"
            list="goals"
            maxLength={120}
            defaultValue={filters.goal}
          />
        </label>
        <label>
          Минимум часов в неделю
          <input
            type="number"
            min={1}
            max={168}
            name="hours"
            defaultValue={filters.hours}
          />
        </label>
        {teams && <small>Курс и ступень относятся к участникам команды.</small>}
        <div className="pair">
          <label>
            Ступень
            <select value={degree} onChange={(e) => setDegree(e.target.value)}>
              <option value="">Любая</option>
              <option value="bachelor">Бакалавриат</option>
              <option value="master">Магистратура</option>
            </select>
          </label>
          <label>
            Курс
            <select name="course" defaultValue={filters.course}>
              <option value="">Любой</option>
              <option>1</option>
              <option>2</option>
              {degree !== 'master' && <option>3</option>}
            </select>
          </label>
        </div>
        {error && <p role="alert">{error}</p>}
        <button>Применить</button>
        <button
          className="quiet"
          type="button"
          onClick={() => apply(emptyFilters)}
        >
          Сбросить
        </button>
      </form>
    </Sheet>
  )
}

function Listing({
  item,
  navigate,
  invite,
}: {
  item: Team | Participant
  navigate: Navigate
  invite: (candidate: Participant) => void
}) {
  const team = 'roles' in item
  return (
    <article>
      <h3>
        {item.name}{' '}
        {team && (
          <b>
            · {item.filled}/{item.capacity}
          </b>
        )}
      </h3>
      {team ? (
        <>
          <p className="excerpt">{item.idea}</p>
          <strong className="theme">Ищут · {item.roles.join(', ')}</strong>
          {item.deadline && <small>Набор до {moscow(item.deadline)}</small>}
        </>
      ) : (
        <>
          <small>
            {degrees[item.degree]} · {item.course} курс
          </small>
          <strong className="theme">
            {[item.role, ...item.additional_roles].join(' · ')}
          </strong>
          {item.description && <p className="multiline">{item.description}</p>}
          <Link url={item.portfolio}>Портфолио</Link>
        </>
      )}
      {item.goal && <p>{item.goal}</p>}
      {item.hours && <small>{item.hours} ч в неделю</small>}
      {item.skills.length > 0 && <p>{item.skills.join(' · ')}</p>}
      {item.reasons.length > 0 && (
        <small className="theme">{item.reasons.join(' · ')}</small>
      )}
      {team ? (
        <button onClick={() => navigate('/teams/' + item.id)}>
          Подробнее о команде
        </button>
      ) : (
        <button className="quiet" onClick={() => invite(item)}>
          Пригласить
        </button>
      )}
    </article>
  )
}

type Props = {
  token: string
  card: EventCard
  profile: Profile | null
  navigate: Navigate
}
export function Discovery({ token, card, profile, navigate }: Props) {
  const [creating, setCreating] = useState(false)
  const [editing, setEditing] = useState(false)
  const client = useQueryClient()
  const [message, setMessage] = useState('')
  const path = '/events/' + card.id
  return (
    <>
      <datalist id="goals">
        {[
          'Получить опыт',
          'Закрыть предмет',
          'Собрать портфолио',
          'Бороться за призовое место',
          'Продолжать проект после мероприятия',
        ].map((x) => (
          <option key={x} value={x} />
        ))}
      </datalist>
      {(card.recruitment_open || card.my_status) && (
        <button
          onClick={() => {
            setMessage('')
            setEditing(true)
          }}
        >
          {card.my_status
            ? 'Моя анкета · ' + statusLabel[card.my_status]
            : 'Ищу команду'}
        </button>
      )}
      {card.recruitment_open && (
        <button className="quiet" onClick={() => setCreating(true)}>
          Создать команду
        </button>
      )}
      {creating && (
        <TeamEditor
          eventId={card.id}
          token={token}
          navigate={navigate}
          capacity={card.max_size}
          hasProfile={!!profile}
          close={() => setCreating(false)}
        />
      )}
      {message && <p role="status">{message}</p>}
      {editing && (
        <SearchEditor
          token={token}
          path={path}
          profile={profile}
          onProfile={() => navigate('/me')}
          open={card.recruitment_open}
          close={() => setEditing(false)}
          saved={(status) => {
            setEditing(false)
            setMessage('Анкета сохранена · ' + statusLabel[status])
            void client.invalidateQueries({ queryKey: ['events'] })
          }}
        />
      )}
      {card.recruitment_open && (
        <Results navigate={navigate} token={token} path={path} card={card} />
      )}
    </>
  )
}
function Results({
  navigate,
  token,
  path,
  card,
}: {
  token: string
  path: string
  card: EventCard
  navigate: Navigate
}) {
  const [candidate, invite] = useState<Participant>()
  const {
    state: { teams, filters, query, offset },
    patch,
    restoreScroll,
  } = useListState(path)
  const [editing, setEditing] = useState(false)

  const params = searchParams(filters, query, offset, pageSize)
  const result = usePrivate<Page<Team | Participant>>(
    token,
    path + (teams ? '/teams?' : '/participants?') + params,
  )
  const page = result.data
  useEffect(() => {
    if (page) restoreScroll()
  }, [page, restoreScroll])
  const active = [
    filters.role,
    filters.skill,
    filters.goal,
    filters.hours && 'От ' + filters.hours + ' ч',
    filters.degree === 'master' || filters.degree === 'bachelor'
      ? degrees[filters.degree]
      : '',
    filters.course && filters.course + ' курс',
  ].filter(Boolean)
  const filtered = query || active.length > 0
  function apply(f: Filters) {
    patch({ filters: f })
    setEditing(false)
  }
  return (
    <>
      <div className="tabs" role="group" aria-label="Результаты">
        <button
          aria-pressed={teams}
          onClick={() => {
            patch({ teams: true })
          }}
        >
          Команды · {card.team_count}
        </button>
        <button
          aria-pressed={!teams}
          onClick={() => {
            patch({ teams: false })
          }}
        >
          Участники · {card.participant_count}
        </button>
      </div>
      <Search
        label={teams ? 'Найти команду' : 'Найти участника'}
        query={query}
        submit={(q) => {
          patch({ query: q })
        }}
      />
      <div className="controls">
        <button className="quiet" onClick={() => setEditing(true)}>
          <SlidersHorizontal size={16} />
          Фильтры
        </button>
        {filtered && (
          <button
            className="quiet"
            onClick={() => {
              patch({ filters: emptyFilters, query: '' })
            }}
          >
            Сбросить
          </button>
        )}
      </div>
      {active.length > 0 && <small>{active.join(' · ')}</small>}
      {editing && (
        <FilterSheet
          filters={filters}
          apply={apply}
          teams={teams}
          close={() => setEditing(false)}
        />
      )}
      {candidate && (
        <Invite
          token={token}
          eventId={card.id}
          candidate={candidate}
          navigate={navigate}
          close={() => invite(undefined)}
        />
      )}
      {result.isError ? (
        <Retry retry={result.refetch} />
      ) : !page ? (
        <p role="status">Ищем…</p>
      ) : (
        <>
          {filtered && <small role="status">Найдено · {page.total}</small>}
          {!page.items.length && (
            <p>
              {filtered
                ? 'Совпадений нет. Измените условия поиска.'
                : teams
                  ? 'Пока нет открытых наборов.'
                  : 'Пока нет активных анкет.'}
            </p>
          )}
          {page.items.map((item) => (
            <Listing
              key={item.id}
              item={item}
              navigate={navigate}
              invite={invite}
            />
          ))}
          <Pager
            total={page.total}
            offset={offset}
            change={(n) => patch({ offset: n })}
          />
        </>
      )}
    </>
  )
}
