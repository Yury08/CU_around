import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight, X } from 'lucide-react'
import { api } from './api'
import { emptyFilters, field, safeLink, type Filters } from './eventData'

export function usePrivate<T>(token: string, path: string) {
  return useQuery({
    queryKey: ['events', path],
    queryFn: () => api<T>(path, token),
    networkMode: 'always',
    gcTime: 0,
    retry: false,
    refetchOnWindowFocus: 'always',
    refetchInterval: 15000,
  })
}

export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (e) {
      setError(
        e instanceof Error && e.name === 'Error'
          ? e.message
          : 'Проверьте соединение и повторите попытку.',
      )
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, run }
}
export function Retry({ retry }: { retry: () => void }) {
  return (
    <div role="alert">
      Не удалось загрузить данные.
      <button className="quiet" onClick={retry}>
        Повторить
      </button>
    </div>
  )
}
export function Sheet({
  title,
  close,
  children,
  busy,
}: {
  title: string
  close: () => void
  children: ReactNode
  busy?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return (
    <dialog
      aria-label={title}
      ref={ref}
      onCancel={(e) => {
        e.preventDefault()
        if (!busy) close()
      }}
    >
      <div className="sheet-heading">
        <h2>{title}</h2>
        <button
          className="quiet icon"
          aria-label="Закрыть"
          disabled={busy}
          onClick={close}
        >
          <X size={20} />
        </button>
      </div>
      {children}
    </dialog>
  )
}

export function Search({
  label,
  query,
  submit,
}: {
  label: string
  query: string
  submit: (value: string) => void
}) {
  return (
    <form
      className="lookup"
      role="search"
      onSubmit={(e) => {
        e.preventDefault()
        submit(field(new FormData(e.currentTarget), 'q'))
      }}
    >
      <input
        key={query}
        type="search"
        aria-label={label}
        name="q"
        maxLength={100}
        placeholder={label}
        defaultValue={query}
      />
      <button>Найти</button>
    </form>
  )
}
export const pageSize = 12
export function Pager({
  total,
  offset,
  change,
}: {
  total: number
  offset: number
  change: (n: number) => void
}) {
  if (!offset && total <= pageSize) return null
  return (
    <div className="pager">
      <button
        className="quiet icon"
        aria-label="Назад"
        disabled={!offset}
        onClick={() => change(offset - pageSize)}
      >
        <ChevronLeft />
      </button>
      {offset < total
        ? `${offset + 1}–${Math.min(offset + pageSize, total)} из ${total}`
        : 'Конец списка'}
      <button
        className="quiet icon"
        aria-label="Далее"
        disabled={offset + pageSize >= total}
        onClick={() => change(offset + pageSize)}
      >
        <ChevronRight />
      </button>
    </div>
  )
}
export function Link({
  url,
  children,
}: {
  url: string | null
  children: ReactNode
}) {
  return url && safeLink(url) ? (
    <a href={url} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  ) : null
}

// Filters stay in this document's memory. Signing out reloads the document.
type ListState = {
  query: string
  offset: number
  teams: boolean
  drafts: boolean
  filters: Filters
}
const lists = new Map<string, { state: ListState; top: number }>()
export function useListState(key: string) {
  const [state, setState] = useState<ListState>(
    () =>
      lists.get(key)?.state ?? {
        query: '',
        offset: 0,
        teams: true,
        drafts: false,
        filters: emptyFilters,
      },
  )
  const restore = useRef(lists.get(key)?.top ?? 0)
  useEffect(() => {
    function remember() {
      lists.set(key, { state, top: window.scrollY })
    }
    remember()
    window.addEventListener('scroll', remember)
    return () => window.removeEventListener('scroll', remember)
  }, [state, key])
  function patch(values: Partial<ListState>) {
    setState((current) => ({ ...current, offset: 0, ...values }))
  }
  function restoreScroll() {
    if (restore.current) {
      window.scrollTo(0, restore.current)
      restore.current = 0
    }
  }
  return { state, patch, restoreScroll }
}
