import {
  degrees,
  field,
  moscow,
  safeLink,
  tags,
  type Team,
} from './eventData.ts'

export type Member = {
  id: string
  name: string
  degree: keyof typeof degrees
  course: number
  role: string
  captain: boolean
  username: string | null
}

export type TeamDetail = Team & {
  captain_role: string
  recruiting: boolean
  description: string
  logo_url: string | null
  chat_url: string | null
  event_id: string
  event_title: string
  registration_url: string | null
  registration_deadline: string | null
  min_size: number
  is_captain: boolean
  is_member: boolean
  recruitment_open: boolean
  archived: boolean
  ready: boolean
  registered: boolean
  needs_review: boolean
  issues: string[]
  members: Member[]
}

export type TeamRequest = {
  id: string
  team_id: string
  team_name: string
  event_id: string
  candidate_id: string
  candidate_name: string
  direction: 'application' | 'invitation'
  role: string
  comment: string
  status: 'pending' | 'accepted' | 'rejected' | 'withdrawn' | 'expired'
  incoming: boolean
}

export type Contact = { username: string | null; share: boolean }
export type Navigate = (path: string) => void
export type TeamView = { token: string; navigate: Navigate }

export function chatLink(url: string | null) {
  return url && /^https:\/\/t\.me\/(?:\+|joinchat\/)?[a-zA-Z0-9_-]+$/.test(url)
    ? url
    : null
}

export function teamInput(form: FormData, free: number) {
  const get = (name: string) => field(form, name)
  const roles = get('roles')
    .split(',')
    .map((r) => r.trim())
    .filter(Boolean)
  if (roles.length > free)
    throw new Error(
      'Свободных мест в команде · ' + free + '. Уберите лишние роли.',
    )
  if (roles.some((r) => r.length > 48))
    throw new Error('В названии роли допустимо до 48 знаков.')
  const logo_url = get('logo_url') || null
  const chat_url = get('chat_url') || null
  if (logo_url && !safeLink(logo_url))
    throw new Error('Для логотипа нужна ссылка HTTPS без контактов.')
  if (chat_url && !chatLink(chat_url))
    throw new Error('Для чата нужна ссылка вида https://t.me/…')
  return {
    name: get('name'),
    idea: get('idea'),
    goal: get('goal'),
    captain_role: get('captain_role'),
    roles,
    skills: tags(get('skills')),
    hours: Number(get('hours')) || null,
    description: get('description'),
    logo_url,
    chat_url,
    recruiting: form.has('recruiting'),
  }
}

export function shareText(
  t: Pick<TeamDetail, 'id' | 'name' | 'event_title' | 'roles' | 'deadline'>,
  origin: string,
) {
  return [
    t.name + ' · ' + t.event_title,
    'Ищем · ' + t.roles.join(', '),
    t.deadline && 'Набор до ' + moscow(t.deadline),
    origin + '/teams/' + t.id,
  ]
    .filter(Boolean)
    .join('\n')
}

export function roster(t: Pick<TeamDetail, 'name' | 'members'>) {
  return [
    t.name,
    ...t.members.map((m) =>
      [
        m.name,
        m.role,
        degrees[m.degree],
        m.course + ' курс',
        m.captain && 'капитан',
      ]
        .filter(Boolean)
        .join(' · '),
    ),
  ].join('\n')
}
