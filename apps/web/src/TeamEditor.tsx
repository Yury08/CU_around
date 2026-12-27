import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from './api'
import { Retry, Sheet, useAction, usePrivate } from './EventUI'
import { field } from './eventData'
import {
  teamInput,
  type Contact,
  type TeamDetail,
  type TeamView,
} from './teamData'

export function ContactSettings({ token }: { token: string }) {
  const result = usePrivate<Contact>(token, '/me/contact')
  const [saved, setSaved] = useState(false)
  const { busy, run, error } = useAction()
  const contact = result.data
  if (result.isError) return <Retry retry={result.refetch} />
  if (!contact) return <p>Загружаем настройки контакта…</p>
  return (
    <form
      onChange={() => setSaved(false)}
      onSubmit={(e) => {
        e.preventDefault()
        const form = new FormData(e.currentTarget)
        void run(async () => {
          await api(
            '/me/contact',
            token,
            {
              username: field(form, 'username').replace(/^@/, '') || null,
              share: form.has('share'),
            },
            'PUT',
          )
          await result.refetch()
          setSaved(true)
        })
      }}
    >
      <h2>Связь в Telegram</h2>
      <label>
        Имя пользователя Telegram
        <input
          name="username"
          placeholder="@username"
          pattern="@?[A-Za-z][A-Za-z0-9_]{4,31}"
          title="От 5 до 32 латинских букв, цифр или знаков подчёркивания. Начните с буквы."
          maxLength={33}
          defaultValue={contact.username ?? ''}
          autoComplete="off"
        />
      </label>
      <small>
        Без номера телефона. Если имени пока нет, добавьте его в настройках
        Telegram. Возможность написать вам зависит от настроек приватности.
      </small>
      <label className="check">
        <input type="checkbox" name="share" defaultChecked={contact.share} />
        Показывать контакт участникам моих команд после вступления
      </label>
      <button className="quiet" disabled={busy}>
        Сохранить контакт
      </button>
      {error && <p role="alert">{error}</p>}
      {saved && <p role="status">Контакт сохранён</p>}
    </form>
  )
}

type Props = TeamView & {
  team?: TeamDetail
  eventId: string
  capacity: number
  hasProfile: boolean
  close: () => void
}

export function TeamEditor({
  token,
  team,
  eventId,
  capacity,
  navigate,
  close,
  hasProfile,
}: Props) {
  const { run, busy, error } = useAction()
  const client = useQueryClient()
  const free = capacity - (team?.filled ?? 1)
  return (
    <Sheet
      title={team ? 'Редактировать команду' : 'Создать команду'}
      close={close}
      busy={busy}
    >
      {!hasProfile ? (
        <>
          <p>Сначала заполните имя, ступень и курс.</p>
          <button onClick={() => navigate('/me')}>Перейти в профиль</button>
        </>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            const form = new FormData(e.currentTarget)
            void run(async () => {
              const body = teamInput(form, free)
              const path = team
                ? '/teams/' + team.id
                : '/events/' + eventId + '/teams'
              try {
                const result = await api<TeamDetail>(
                  path,
                  token,
                  body,
                  team ? 'PUT' : 'POST',
                )
                close()
                if (!team) navigate('/teams/' + result.id)
              } finally {
                await client.invalidateQueries({ queryKey: ['events'] })
              }
            })
          }}
        >
          {!team && (
            <p>
              Вы станете капитаном и займёте одно место. Анкета поиска на этом
              событии закроется. Если вы разрешили показ контакта, его увидят
              участники команды.
            </p>
          )}
          <fieldset disabled={busy}>
            <label>
              Название команды
              <input
                name="name"
                required
                maxLength={80}
                defaultValue={team?.name}
              />
            </label>
            <label>
              Идея
              <textarea
                name="idea"
                required
                maxLength={500}
                defaultValue={team?.idea}
              />
            </label>
            <label>
              Цель команды
              <input
                name="goal"
                list="goals"
                required
                maxLength={120}
                defaultValue={team?.goal}
              />
            </label>
            <label>
              Роль капитана
              <input
                name="captain_role"
                required
                maxLength={48}
                defaultValue={team?.captain_role}
              />
            </label>
            <label>
              Открытые места
              <input
                name="roles"
                placeholder="Backend, Backend, Дизайнер"
                defaultValue={team?.roles.join(', ')}
              />
            </label>
            <small>
              Свободно · {free}. Укажите роли через запятую. Для двух мест одной
              роли повторите её дважды.
            </small>
            <label className="check">
              <input
                name="recruiting"
                type="checkbox"
                defaultChecked={team?.recruiting ?? true}
              />
              Вести набор при наличии открытых мест
            </label>
            <label>
              Навыки через запятую
              <input name="skills" defaultValue={team?.skills.join(', ')} />
            </label>
            <label>
              Часов в неделю
              <input
                type="number"
                min={1}
                max={168}
                name="hours"
                defaultValue={team?.hours ?? ''}
              />
            </label>
            <label>
              Описание
              <textarea
                name="description"
                rows={3}
                maxLength={1000}
                defaultValue={team?.description}
              />
            </label>
            <label>
              Ссылка на логотип
              <input
                name="logo_url"
                type="url"
                maxLength={500}
                placeholder="https://"
                defaultValue={team?.logo_url ?? ''}
              />
            </label>
            <small>Не указывайте контакты в открытых полях.</small>
            <label>
              Чат команды
              <input
                name="chat_url"
                type="url"
                maxLength={500}
                placeholder="https://t.me/"
                defaultValue={team?.chat_url ?? ''}
              />
            </label>
            <small>Ссылка на чат доступна только участникам команды.</small>
            {error && <p role="alert">{error}</p>}
            <button>Сохранить команду</button>
          </fieldset>
        </form>
      )}
    </Sheet>
  )
}
