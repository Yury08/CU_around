import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  ChevronRight,
  CalendarDays,
  Plus,
  Users,
} from 'lucide-react'
import { api } from './api'
import { moscow, statusLabel, type EventCard, type Page } from './eventData'
import { EventEditor } from './EventEditor'
import {
  Link,
  Pager,
  Retry,
  Search,
  Sheet,
  pageSize,
  useAction,
  useListState,
  usePrivate,
} from './EventUI'
import { Discovery } from './Discovery'
import type { Profile } from './Account'

type Props = {
  token: string
  admin: boolean
  profile: Profile | null
  id: string | null
  navigate: (path: string, replace?: boolean) => void
}
function Summary({ card }: { card: EventCard }) {
  const { min_size: min, max_size: max } = card
  return (
    <>
      <p className="theme">{card.theme}</p>
      {card.status === 'draft' ? (
        <b>Черновик</b>
      ) : card.status === 'cancelled' ? (
        <b className="danger">Мероприятие отменено</b>
      ) : (
        card.participation === 'team' &&
        !card.recruitment_open && <b>Набор завершён</b>
      )}
      {card.participation === 'team' ? (
        <p>
          <Users size={16} /> В команде · {min === max ? min : min + '–' + max}{' '}
          чел.
        </p>
      ) : (
        <p>Индивидуальное участие</p>
      )}
      {card.recruitment_deadline && (
        <p>
          <CalendarDays size={16} /> Набор до{' '}
          {moscow(card.recruitment_deadline)}
        </p>
      )}
      {card.registration_deadline && (
        <p>Регистрация до {moscow(card.registration_deadline)}</p>
      )}
      {card.starts_at && <p>Начало · {moscow(card.starts_at)}</p>}
    </>
  )
}
function CardDetails({ card }: { card: EventCard }) {
  return (
    <>
      <h1>{card.title}</h1>
      <Summary card={card} />
      {card.ends_at && <p>Окончание · {moscow(card.ends_at)}</p>}
      {card.restrictions && <p>Условия · {card.restrictions}</p>}
      {card.participation === 'team' && (
        <>
          <small>
            {card.mixed_courses ? 'Можно с разных курсов' : 'Только один курс'}{' '}
            ·{' '}
            {card.single_team
              ? 'Одна команда на студента'
              : 'Можно в нескольких командах'}
          </small>
          {!!card.required_roles.length && (
            <p>Обязательные роли · {card.required_roles.join(', ')}</p>
          )}
          {!!card.recommended_roles.length && (
            <p>Рекомендуемые роли · {card.recommended_roles.join(', ')}</p>
          )}
        </>
      )}
      <details>
        <summary>О мероприятии</summary>
        <strong>
          {[card.category, card.format, card.organizer]
            .filter(Boolean)
            .join(' · ')}
        </strong>
        <p className="multiline">{card.description}</p>
        {card.checked_at && (
          <small>Проверено · {moscow(card.checked_at)}</small>
        )}
        <Link url={card.source_url}>Первоисточник</Link>
        {card.status === 'published' && card.registration_url && (
          <>
            <Link url={card.registration_url}>Регистрация у организатора</Link>
            {card.participation === 'team' && (
              <small>Команду регистрирует капитан.</small>
            )}
          </>
        )}
      </details>
      {card.status === 'published' && (
        <label>
          Ссылка на событие
          <input
            readOnly
            onFocus={(e) => e.target.select()}
            value={location.origin + '/events/' + card.id}
          />
        </label>
      )}
    </>
  )
}

function EventPage({ token, id, admin, profile, navigate }: Props) {
  const result = usePrivate<EventCard>(token, '/events/' + id)
  const [edit, setEdit] = useState(false)
  const [confirm, setConfirm] = useState<'archive' | 'cancel' | null>(null)
  const { run, busy, error } = useAction()
  const card = result.data
  const toCatalog = () => navigate('/')
  const archive = confirm === 'archive'
  return (
    <>
      <button className="quiet back" onClick={toCatalog}>
        <ArrowLeft size={18} />
        Все мероприятия
      </button>
      {result.isError ? (
        <>
          <h1>Событие недоступно</h1>
          <Retry retry={result.refetch} />
        </>
      ) : !card ? (
        <p role="status">Загружаем событие…</p>
      ) : (
        <>
          <CardDetails card={card} />
          {card.participation === 'team' && card.status !== 'draft' && (
            <Discovery
              token={token}
              card={card}
              profile={profile}
              onProfile={() => navigate('/me')}
            />
          )}
          {admin && (
            <>
              <h2>Управление</h2>
              {card.status !== 'cancelled' && (
                <>
                  <button onClick={() => setEdit(true)}>
                    Редактировать событие
                  </button>
                  {edit && (
                    <EventEditor
                      token={token}
                      card={card}
                      close={() => setEdit(false)}
                      done={() => {
                        setEdit(false)
                        void result.refetch()
                      }}
                    />
                  )}
                </>
              )}
              {card.status === 'published' && (
                <button
                  className="quiet danger"
                  onClick={() => setConfirm('cancel')}
                >
                  Отменить мероприятие
                </button>
              )}
              <button
                className="quiet danger"
                onClick={() => setConfirm('archive')}
              >
                В архив
              </button>
              {confirm && (
                <Sheet
                  title={
                    archive ? 'Архивировать событие?' : 'Отменить событие?'
                  }
                  busy={busy}
                  close={() => setConfirm(null)}
                >
                  <p>
                    {archive
                      ? 'После архивации ссылка перестанет открываться.'
                      : 'Набор прекратится. Карточка останется в каталоге с пометкой об отмене.'}
                  </p>
                  {error && <p role="alert">{error}</p>}
                  <button
                    disabled={busy}
                    onClick={() =>
                      void run(async () => {
                        await api(
                          '/events/' + id + '/' + confirm,
                          token,
                          undefined,
                          'POST',
                        )
                        setConfirm(null)
                        if (archive) navigate('/', true)
                        else await result.refetch()
                      })
                    }
                  >
                    {archive ? 'Подтвердить архивацию' : 'Подтвердить отмену'}
                  </button>
                </Sheet>
              )}
            </>
          )}
        </>
      )}
    </>
  )
}

export function Events(props: Props) {
  const initial = useRef(!props.id)
  if (props.id) {
    return <EventPage key={props.id} {...props} />
  }
  return <Catalog {...props} initial={initial} />
}

function Catalog({
  token,
  admin,
  navigate,
  initial,
}: Props & { initial: { current: boolean } }) {
  const [create, setCreate] = useState(false)
  const {
    state: { query, drafts, offset },
    patch,
    restoreScroll,
  } = useListState('/events')
  const result = usePrivate<Page<EventCard>>(
    token,
    '/events?' +
      new URLSearchParams({
        q: query,
        limit: String(pageSize),
        offset: String(offset),
        drafts: String(drafts),
      }),
  )
  const page = result.data
  useEffect(() => {
    if (!page || result.isFetching) return
    if (
      initial.current &&
      page.total === 1 &&
      page.items[0]?.recruitment_open &&
      !admin &&
      !query
    ) {
      navigate('/events/' + page.items[0].id, true)
    } else restoreScroll()
    initial.current = false
  }, [page, admin, query, navigate, result.isFetching, initial, restoreScroll])
  return (
    <>
      <h1>Мероприятия</h1>
      {admin && (
        <>
          <button onClick={() => setCreate(true)}>
            <Plus size={18} />
            Создать событие
          </button>
          {create && (
            <EventEditor
              token={token}
              close={() => setCreate(false)}
              done={(card) => {
                setCreate(false)
                patch({ drafts: card.status === 'draft', query: '' })
                navigate('/events/' + card.id)
              }}
            />
          )}
          <button
            className="quiet"
            onClick={() => {
              patch({ drafts: !drafts, query: '' })
            }}
          >
            {drafts ? 'К публикациям' : 'Черновики'}
          </button>
        </>
      )}
      {drafts && <h2>Черновики</h2>}
      <Search
        label="Найти мероприятие"
        query={query}
        submit={(q) => {
          patch({ query: q })
        }}
      />
      {query && (
        <button
          className="quiet"
          onClick={() => {
            patch({ query: '' })
          }}
        >
          Сбросить поиск
        </button>
      )}
      {result.isError ? (
        <Retry retry={result.refetch} />
      ) : !page ? (
        <p role="status">Загружаем мероприятия…</p>
      ) : (
        <>
          {!page.items.length && (
            <p>
              {query
                ? 'Ничего не найдено. Попробуйте другую тему.'
                : drafts
                  ? 'Черновиков пока нет.'
                  : 'Пока нет опубликованных мероприятий.'}
            </p>
          )}
          {page.items.map((card) => (
            <article key={card.id}>
              <small>
                {[card.category, card.format].filter(Boolean).join(' · ')}
              </small>
              <h2>
                <button
                  className="card-title"
                  onClick={() => {
                    navigate('/events/' + card.id)
                  }}
                >
                  {card.title}
                  <ChevronRight aria-hidden />
                </button>
              </h2>
              <Summary card={card} />
              {card.recruitment_open && (
                <small>
                  Команды · {card.team_count} · Участники ·{' '}
                  {card.participant_count}
                </small>
              )}
              {card.my_status && (
                <strong>Моя анкета · {statusLabel[card.my_status]}</strong>
              )}
            </article>
          ))}
          <Pager
            total={page.total}
            offset={offset}
            change={(n) => {
              patch({ offset: n })
              window.scrollTo(0, 0)
            }}
          />
        </>
      )}
    </>
  )
}
