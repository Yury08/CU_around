export type Status = 'draft' | 'active' | 'paused' | 'closed'
export const statusLabel = {
  draft: 'Черновик',
  active: 'Активна',
  paused: 'На паузе',
  closed: 'Закрыта',
}
export type EventCard = {
  id: string
  title: string
  published_at: string | null
  theme: string
  description: string
  organizer: string
  category: string
  format: string
  restrictions: string
  source_url: string | null
  registration_url: string | null
  external_id: string
  origin: string
  participation: 'team' | 'individual'
  starts_at: string | null
  ends_at: string | null
  recruitment_deadline: string | null
  registration_deadline: string | null
  checked_at: string | null
  min_size: number
  max_size: number
  recommended_roles: string[]
  required_roles: string[]
  mixed_courses: boolean
  single_team: boolean
  status: 'draft' | 'published' | 'cancelled'
  recruitment_open: boolean
  team_count: number
  participant_count: number
  my_status: Status | null
}
export type Page<T> = { items: T[]; total: number }
export type SearchForm = {
  role: string
  additional_roles: string[]
  skills: string[]
  goal: string
  description: string
  portfolio: string | null
  hours: number | null
  status: Status
}
export type Participant = Omit<SearchForm, 'status'> & {
  id: string
  name: string
  degree: 'bachelor' | 'master'
  course: number
  reasons: string[]
}
export type Team = {
  id: string
  name: string
  idea: string
  roles: string[]
  skills: string[]
  filled: number
  capacity: number
  goal: string
  hours: number | null
  deadline: string | null
  reasons: string[]
}
export const degrees = { bachelor: 'Бакалавриат', master: 'Магистратура' }
export function moscow(date: string) {
  return (
    new Date(date).toLocaleString('ru-RU', {
      timeZone: 'Europe/Moscow',
      dateStyle: 'medium',
      timeStyle: 'short',
    }) + ' МСК'
  )
}
export function localInput(date?: string | null) {
  if (!date) return ''
  return new Date(Date.parse(date) + 3 * 3600000)
    .toISOString()
    .replace(/(\.000)?Z$/, '')
    .replace(/:00$/, '')
}
export function timestamp(value: string) {
  if (!value) return null
  return value + (value.length === 16 ? ':00' : '') + '+03:00'
}
export function tags(input: string) {
  const values = input
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean)
  const unique = values.filter(
    (x, i) =>
      values.findIndex((y) => y.toLowerCase() === x.toLowerCase()) === i,
  )
  if (unique.length > 12 || unique.some((x) => x.length > 48))
    throw new Error('В каждом списке допустимо до 12 значений по 48 символов.')
  return unique
}
export function field(form: FormData, key: string) {
  return String(form.get(key) ?? '').trim()
}
export function safeLink(value: string) {
  if (!/^https:\/\//i.test(value) || /@|%40|\\/i.test(value)) return false
  try {
    const { hostname, username, password } = new URL(value)
    return (
      !username &&
      !password &&
      !/(^|\.)(t\.me|telegram\.me|telegram\.dog|wa\.me|whatsapp\.com)$/i.test(
        hostname.replace(/\.+$/, ''),
      )
    )
  } catch {
    return false
  }
}
export function eventInput(form: FormData, status: 'draft' | 'published') {
  const get = (key: string) => field(form, key)
  for (const key of ['source_url', 'registration_url']) {
    if (get(key) && !safeLink(get(key)))
      throw new Error('Проверьте ссылки. Нужен адрес HTTPS без контактов.')
  }
  const team = get('participation') === 'team'
  const min = team ? Number(get('min_size')) : 1
  const max = team ? Number(get('max_size')) : 1
  if (min > max) throw new Error('Минимум участников больше максимума.')
  const start = timestamp(get('starts_at'))
  const end = timestamp(get('ends_at'))
  if (start && end && Date.parse(start) > Date.parse(end))
    throw new Error('Конец события раньше начала.')
  return {
    title: get('title'),
    theme: get('theme'),
    description: get('description'),
    organizer: get('organizer'),
    category: get('category'),
    format: get('format'),
    restrictions: get('restrictions'),
    source_url: get('source_url') || null,
    registration_url: get('registration_url') || null,
    external_id: get('external_id'),
    origin: get('origin') || 'manual',
    participation: get('participation'),
    starts_at: start,
    ends_at: end,
    checked_at: timestamp(get('checked_at')),
    recruitment_deadline: team ? timestamp(get('recruitment_deadline')) : null,
    registration_deadline: timestamp(get('registration_deadline')),
    min_size: min,
    max_size: max,
    recommended_roles: team ? tags(get('recommended_roles')) : [],
    required_roles: team ? tags(get('required_roles')) : [],
    mixed_courses: !team || form.has('mixed_courses'),
    single_team: !team || form.has('single_team'),
    status,
  }
}

export function searchInput(form: FormData, status: Status): SearchForm {
  const role = field(form, 'role')
  const additional_roles = tags(field(form, 'additional_roles'))
  const skills = tags(field(form, 'skills'))
  const description = field(form, 'description')
  const goal = field(form, 'goal')
  const portfolio = field(form, 'portfolio') || null
  if (status === 'active' && !role)
    throw new Error('Для публикации укажите основную роль.')
  if (
    role &&
    additional_roles.some((x) => x.toLowerCase() === role.toLowerCase())
  )
    throw new Error('Уберите основную роль из дополнительных.')
  if (
    [role, ...additional_roles, ...skills, description, goal].some((value) =>
      /@|https?:\/\/|www\.|\b(?:t\.me|telegram\.me|telegram\.dog|wa\.me|whatsapp\.com)\b|(?:\+?\d[ ().-]*){10}/i.test(
        value,
      ),
    )
  )
    throw new Error('Уберите почту, контакты и ссылки из текста анкеты.')
  if (portfolio && !safeLink(portfolio))
    throw new Error('Для портфолио нужна ссылка HTTPS без контактных данных.')
  return {
    role,
    additional_roles,
    skills,
    description,
    goal,
    portfolio,
    hours: Number(field(form, 'hours')) || null,
    status,
  }
}
export const emptyFilters = {
  role: '',
  skill: '',
  goal: '',
  degree: '',
  course: '',
  hours: '',
}
export type Filters = typeof emptyFilters
export function searchParams(
  filters: Filters,
  query: string,
  offset: number,
  limit: number,
) {
  const params = new URLSearchParams({
    q: query,
    limit: String(limit),
    offset: String(offset),
  })
  for (const [name, value] of Object.entries(filters)) {
    if (name === 'skill')
      tags(value).forEach((skill) => params.append('skill', skill))
    else if (value) params.set(name, value)
  }
  return params
}
