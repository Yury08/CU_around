import { useState } from 'react'
import { api } from './api'
import { eventInput, localInput, type EventCard } from './eventData'
import { Sheet, useAction } from './EventUI'

type Props = {
  token: string
  card?: EventCard
  done: (event: EventCard) => void
  close: () => void
}
export function EventEditor({ token, card, done, close }: Props) {
  const [team, setTeam] = useState(card?.participation !== 'individual')
  const { run, busy, error } = useAction()
  const published = card?.status === 'published'
  function date(
    key:
      | 'starts_at'
      | 'ends_at'
      | 'recruitment_deadline'
      | 'registration_deadline'
      | 'checked_at',
    label: string,
  ) {
    return (
      <label>
        {label} (МСК)
        <input
          type="datetime-local"
          step="any"
          name={key}
          defaultValue={localInput(card?.[key])}
        />
      </label>
    )
  }
  return (
    <Sheet
      title={card ? 'Редактировать событие' : 'Новое событие'}
      close={close}
      busy={busy}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault()
          const form = new FormData(e.currentTarget)
          const submit = (e.nativeEvent as SubmitEvent).submitter
          const draft = submit?.getAttribute('value') === 'draft'
          void run(async () => {
            const body = eventInput(form, draft ? 'draft' : 'published')
            done(
              await api<EventCard>(
                card ? '/events/' + card.id : '/events',
                token,
                body,
                card ? 'PUT' : 'POST',
              ),
            )
          })
        }}
      >
        <label>
          Название
          <input
            name="title"
            defaultValue={card?.title}
            maxLength={120}
            required
          />
        </label>
        <label>
          Тема
          <input
            name="theme"
            defaultValue={card?.theme}
            maxLength={160}
            required
          />
        </label>
        <label>
          Описание
          <textarea
            name="description"
            rows={4}
            maxLength={2000}
            defaultValue={card?.description}
            required
          />
        </label>
        <label>
          Организатор
          <input
            name="organizer"
            maxLength={120}
            defaultValue={card?.organizer}
          />
        </label>
        <div className="pair">
          <label>
            Категория
            <input
              name="category"
              maxLength={120}
              defaultValue={card?.category}
              placeholder="Буткемп"
            />
          </label>
          <label>
            Формат
            <input
              name="format"
              maxLength={120}
              defaultValue={card?.format}
              placeholder="Очный"
            />
          </label>
        </div>
        <label>
          Ограничения участия
          <textarea
            name="restrictions"
            rows={2}
            maxLength={1000}
            defaultValue={card?.restrictions}
          />
        </label>
        <h3>Правила участия</h3>
        <label>
          Тип участия
          <select
            name="participation"
            value={team ? 'team' : 'individual'}
            onChange={(e) => setTeam(e.target.value === 'team')}
          >
            <option value="team">Командное</option>
            <option value="individual">Индивидуальное</option>
          </select>
        </label>
        {team && (
          <>
            <div className="pair">
              <label>
                Минимум участников
                <input
                  name="min_size"
                  type="number"
                  defaultValue={card?.min_size ?? 4}
                  min={1}
                  required
                />
              </label>
              <label>
                Максимум участников
                <input
                  name="max_size"
                  type="number"
                  defaultValue={card?.max_size ?? 5}
                  min={1}
                  required
                />
              </label>
            </div>
            <label className="check">
              <input
                type="checkbox"
                name="mixed_courses"
                defaultChecked={card?.mixed_courses ?? true}
              />
              Можно с разных курсов
            </label>
            <label className="check">
              <input
                type="checkbox"
                name="single_team"
                defaultChecked={card?.single_team ?? true}
              />
              Одна команда на студента
            </label>
            <label>
              Рекомендуемые роли
              <input
                name="recommended_roles"
                defaultValue={card?.recommended_roles.join(', ')}
              />
            </label>
            <label>
              Обязательные роли
              <input
                name="required_roles"
                defaultValue={card?.required_roles.join(', ')}
              />
            </label>
            <small>
              Разделяйте роли запятыми. До 12 значений в каждом списке.
            </small>
          </>
        )}
        <h3>Сроки и регистрация</h3>
        {team && date('recruitment_deadline', 'Окончание набора')}
        {date('registration_deadline', 'Окончание регистрации')}
        {date('starts_at', 'Начало мероприятия')}
        {date('ends_at', 'Конец мероприятия')}
        <label>
          Ссылка на регистрацию
          <input
            type="url"
            pattern="https://.+"
            name="registration_url"
            placeholder="https://"
            maxLength={500}
            defaultValue={card?.registration_url ?? ''}
          />
        </label>
        <label>
          Ссылка на источник
          <input
            type="url"
            pattern="https://.+"
            name="source_url"
            placeholder="https://"
            maxLength={500}
            defaultValue={card?.source_url ?? ''}
          />
        </label>
        <label>
          Происхождение записи
          <input
            name="origin"
            maxLength={80}
            defaultValue={card?.origin ?? 'manual'}
          />
        </label>
        {date('checked_at', 'Последняя проверка')}
        <label>
          Внешний идентификатор
          <input
            name="external_id"
            maxLength={120}
            defaultValue={card?.external_id ?? ''}
          />
        </label>
        <p>Публикацию увидят студенты с подтверждённой почтой.</p>
        {error && <p role="alert">{error}</p>}
        <button disabled={busy}>
          {published ? 'Сохранить изменения' : 'Опубликовать'}
        </button>
        {!published && (
          <button className="quiet" value="draft" disabled={busy}>
            Сохранить черновик
          </button>
        )}
      </form>
    </Sheet>
  )
}
