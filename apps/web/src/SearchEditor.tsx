import { api } from './api'
import {
  degrees,
  searchInput,
  statusLabel,
  type SearchForm,
  type Status,
} from './eventData'
import { Retry, Sheet, useAction, usePrivate } from './EventUI'
import type { Profile } from './Account'

type Props = {
  token: string
  path: string
  open: boolean
  profile: Profile | null
  onProfile: () => void
  close: () => void
  saved: (status: Status) => void
}

export function SearchEditor({
  token,
  path,
  profile,
  open,
  onProfile,
  close,
  saved,
}: Props) {
  const result = usePrivate<SearchForm | null>(token, path + '/me')
  const { run, busy, error } = useAction()
  const mine = result.data
  const status = mine?.status
  const canPublish = profile && profile.visibility !== 'hidden'
  const locked = !open || status === 'closed'
  async function save(body: SearchForm) {
    const next = await api<SearchForm>(path + '/me', token, body, 'PUT')
    saved(next.status)
  }
  return (
    <Sheet
      title={status ? 'Моя анкета' : 'Ищу команду'}
      close={close}
      busy={busy}
    >
      {result.isError ? (
        <Retry retry={result.refetch} />
      ) : mine === undefined ? (
        <p>Загружаем анкету…</p>
      ) : (
        <>
          {status && <strong>{statusLabel[status]}</strong>}
          {!open && (
            <p>Набор завершён. Анкета не показывается другим студентам.</p>
          )}
          {profile && (
            <p>
              {profile.name} · {degrees[profile.degree]} · {profile.course} курс
            </p>
          )}
          {!canPublish && open && (
            <>
              <p>
                {!profile
                  ? 'Для публикации заполните имя, ступень и курс в профиле.'
                  : 'Для публикации откройте профиль на время поиска.'}
              </p>
              <button onClick={onProfile}>Перейти в профиль</button>
            </>
          )}
          {(!locked || (status === 'closed' && open)) && (
            <small>
              Анкету увидят подтверждённые студенты на этом мероприятии. Не
              указывайте контакты. Изменения не затронут общий профиль.
            </small>
          )}
          <form
            onSubmit={(e) => {
              e.preventDefault()
              const form = new FormData(e.currentTarget)
              const requested = (
                e.nativeEvent as SubmitEvent
              ).submitter?.getAttribute('value')
              const next =
                requested === 'active'
                  ? 'active'
                  : status === 'paused'
                    ? 'paused'
                    : status === 'active'
                      ? 'active'
                      : 'draft'
              void run(() => save(searchInput(form, next)))
            }}
          >
            <fieldset disabled={!open || busy}>
              <label>
                Основная роль
                <input
                  name="role"
                  maxLength={48}
                  defaultValue={mine?.role}
                  placeholder="Backend"
                />
              </label>
              <label>
                Дополнительные роли
                <input
                  name="additional_roles"
                  defaultValue={mine?.additional_roles.join(', ')}
                />
              </label>
              <label>
                Навыки
                <input
                  name="skills"
                  defaultValue={mine?.skills.join(', ')}
                  placeholder="Python, SQL"
                />
              </label>
              <small>
                Разделяйте роли и навыки запятыми. До 12 значений в каждом
                списке.
              </small>
              <label>
                Часов в неделю
                <input
                  type="number"
                  min={1}
                  max={168}
                  name="hours"
                  defaultValue={mine?.hours ?? ''}
                />
              </label>
              <label>
                Цель участия
                <input
                  name="goal"
                  list="goals"
                  maxLength={120}
                  defaultValue={mine?.goal}
                />
              </label>
              <label>
                Описание для события
                <textarea
                  name="description"
                  rows={4}
                  maxLength={800}
                  defaultValue={mine?.description ?? profile?.bio ?? ''}
                />
              </label>
              <label>
                Портфолио
                <input
                  type="url"
                  pattern="https://.+"
                  maxLength={500}
                  placeholder="https://"
                  name="portfolio"
                  defaultValue={mine?.portfolio ?? ''}
                />
              </label>
              {open && (
                <>
                  {status === 'active' || status === 'paused' ? (
                    <button>Сохранить изменения</button>
                  ) : (
                    <>
                      <button disabled={!canPublish} value="active">
                        Опубликовать анкету
                      </button>
                      <button className="quiet" value="draft">
                        Сохранить черновик
                      </button>
                    </>
                  )}
                  {status === 'paused' && canPublish && (
                    <button value="active">Возобновить</button>
                  )}
                </>
              )}
            </fieldset>
          </form>
          {mine && status !== 'closed' && (
            <>
              <small>
                Смена статуса применяется к сохранённой версии анкеты.
              </small>
              {status === 'active' && open && (
                <button
                  className="quiet"
                  disabled={busy}
                  onClick={() =>
                    void run(() => save({ ...mine, status: 'paused' }))
                  }
                >
                  Приостановить
                </button>
              )}
              <button
                className="quiet danger"
                disabled={busy}
                onClick={() =>
                  void run(() => save({ ...mine, status: 'closed' }))
                }
              >
                Закрыть анкету
              </button>
            </>
          )}
          {error && <p role="alert">{error}</p>}
        </>
      )}
    </Sheet>
  )
}
