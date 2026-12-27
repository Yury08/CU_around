import { test } from 'node:test'
import assert from 'node:assert/strict'
import { chatLink, roster, shareText, teamInput } from './teamData.ts'

test('Два места на одну роль не схлопываются, пауза сохраняется', () => {
  const form = new FormData()
  form.set('roles', 'Backend, Backend, , Дизайн')
  form.set('skills', 'React, React')
  form.set('event_id', 'wrong')
  form.set('is_captain', 'true')
  assert.throws(() => teamInput(form, 2))
  const body = teamInput(form, 3)
  assert.deepEqual(body.roles, ['Backend', 'Backend', 'Дизайн'])
  assert.deepEqual(body.skills, ['React'])
  assert.equal(body.recruiting, false)
  assert.ok(!('is_captain' in body || 'event_id' in body))
  form.set('recruiting', 'on')
  assert.equal(teamInput(form, 3).recruiting, true)
})

test('Ссылка на чат допустима только в отдельном поле', () => {
  const form = new FormData()
  form.set('logo_url', 'https://t.me/+example')
  assert.throws(() => teamInput(form, 1))
  form.delete('logo_url')
  form.set('chat_url', 'https://t.me/+example')
  assert.equal(teamInput(form, 1).chat_url, 'https://t.me/+example')
  for (const url of [
    'https://t.me.example.org/link',
    'https://t.me@evil.example',
    'https://t.me/+link?secret',
    'javascript:void(0)',
  ]) {
    assert.equal(chatLink(url), null)
    form.set('chat_url', url)
    assert.throws(() => teamInput(form, 1))
  }
})

test('Превью ссылки и копирование состава исключают контакты', () => {
  const team = {
    id: 'myteam',
    name: 'Пульс',
    event_title: 'Спринт',
    deadline: '2027-01-05T23:10:00Z',
    roles: ['QA', 'UX'],
    chat_url: 'https://t.me/+secret',
    members: [
      {
        name: 'Участник',
        username: 'secret',
        role: 'PM',
        captain: true,
        degree: 'master' as const,
        course: 2,
        id: 'private',
      },
    ],
  }
  const text = shareText(team, 'https://demo.test')
  assert.match(text, /Пульс · Спринт/)
  assert.match(text, /QA, UX/)
  assert.match(text, /МСК/)
  assert.match(text, /https:\/\/demo.test\/teams\/myteam$/)
  assert.doesNotMatch(text, /secret|Участник|private/)
  assert.match(roster(team), /Участник · PM · Магистратура · 2 курс · капитан/)
  assert.doesNotMatch(roster(team), /secret|private/)
})
