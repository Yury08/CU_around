import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  eventInput,
  localInput,
  timestamp,
  searchInput,
  searchParams,
  emptyFilters,
  tags,
} from './eventData.ts'

function form(values: Record<string, string>) {
  const data = new FormData()
  for (const [name, value] of Object.entries(values)) data.set(name, value)
  return data
}

test('Время редактирования остаётся московским при смене суток и часового пояса', () => {
  assert.equal(timestamp(''), null)
  assert.equal(localInput(null), '')
  assert.equal(localInput('2027-01-05T23:10:00Z'), '2027-01-06T02:10')
  const instant = '2027-06-05T23:59:03.200-07:00'
  assert.equal(Date.parse(timestamp(localInput(instant))!), Date.parse(instant))
})

test('У события независимые сроки, командные поля не попадают в индивидуальные события', () => {
  const data = form({
    participation: 'team',
    min_size: '4',
    max_size: '5',
    mixed_courses: 'on',
    required_roles: 'Backend, Дизайн',
    recruitment_deadline: '2027-01-06T08:30',
    registration_deadline: '2027-01-10T09:00',
  })
  const body = eventInput(data, 'published')
  assert.equal(body.recruitment_deadline, '2027-01-06T08:30:00+03:00')
  assert.equal(body.registration_deadline, '2027-01-10T09:00:00+03:00')
  assert.equal(body.mixed_courses, true)
  assert.deepEqual(body.required_roles, ['Backend', 'Дизайн'])
  data.set('min_size', '6')
  assert.throws(() => eventInput(data, 'published'))
  data.set('participation', 'individual')
  const solo = eventInput(data, 'draft')
  assert.deepEqual(
    [
      solo.min_size,
      solo.max_size,
      solo.required_roles,
      solo.recruitment_deadline,
      solo.status,
    ],
    [1, 1, [], null, 'draft'],
  )
})

test('Фильтры сохраняют навыки по отдельности, без ограничения по курсу по умолчанию', () => {
  const params = searchParams(
    { ...emptyFilters, skill: 'C++, SQL, sql', role: 'Аналитик' },
    'R&D',
    12,
    12,
  )
  assert.deepEqual(new URLSearchParams(params.toString()).getAll('skill'), [
    'C++',
    'SQL',
  ])
  assert.equal(params.has('course'), false)
  assert.equal(params.has('degree'), false)
  assert.equal(params.get('q'), 'R&D')
  assert.equal(params.get('offset'), '12')
  assert.throws(() => tags('x'.repeat(49)))
})

test('Анкета не включает поля владельца, требует роль только при публикации', () => {
  const data = form({ name: 'Имя', email: 'private', visibility: 'students' })
  assert.throws(() => searchInput(data, 'active'))
  assert.deepEqual(searchInput(data, 'draft'), {
    role: '',
    additional_roles: [],
    skills: [],
    description: '',
    goal: '',
    portfolio: null,
    hours: null,
    status: 'draft',
  })
  data.set('role', 'Backend')
  data.set('additional_roles', 'backend')
  assert.throws(() => searchInput(data, 'active'))
  data.set('additional_roles', 'QA')
  assert.deepEqual(searchInput(data, 'active').additional_roles, ['QA'])
})

test('Контакты и небезопасные ссылки не отправляются в анкете', () => {
  for (const description of [
    '@username',
    'https://example.test',
    '1234567890',
    't.me/test',
  ]) {
    assert.throws(() => searchInput(form({ description }), 'draft'))
  }
  for (const portfolio of [
    'http://example.test',
    'javascript:void(0)',
    'https://example.test/%40name',
    'https://t.me/test',
    'https://student.t.me',
    'https://wa.me/number',
    'https://chat.whatsapp.com/example',
    'https://telegram.dog./name',
  ]) {
    assert.throws(() => searchInput(form({ portfolio }), 'draft'))
  }
})
