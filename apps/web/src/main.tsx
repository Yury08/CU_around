import { Account } from './Account'
import { createRoot } from 'react-dom/client'
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from '@tanstack/react-query'
import { Check, LoaderCircle, RefreshCw, Unplug, Orbit } from 'lucide-react'
import { checkHealth } from './health'
import './style.css'

const client = new QueryClient()

function Connection() {
  const { data, isFetching, isError, refetch } = useQuery({
    queryKey: ['health'],
    queryFn: ({ signal }) => checkHealth(signal),
    retry: false,
    networkMode: 'always',
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  const ok = !isError && data?.status === 'ok'
  const Icon = isFetching ? LoaderCircle : ok ? Check : Unplug
  return (
    <main>
      <header>
        <Orbit aria-hidden /> CU-Around
      </header>
      <section>
        <div role="status" aria-atomic="true">
          <span className={isFetching ? 'busy' : ok ? 'ok' : 'error'}>
            <Icon size={34} aria-hidden />
          </span>
          <h1>
            {isFetching
              ? 'Проверяем связь'
              : ok
                ? 'Связь установлена'
                : 'Сервис недоступен'}
          </h1>
          <p>
            {isFetching
              ? 'Ждём ответ локального сервера…'
              : ok
                ? 'API отвечает. PostgreSQL и Redis доступны.'
                : isError
                  ? 'Не удалось получить ответ API. Проверьте запуск локального сервера.'
                  : 'API отвечает, но нет связи с PostgreSQL или Redis.'}
          </p>
        </div>
        <button disabled={isFetching} onClick={() => void refetch()}>
          <RefreshCw size={18} aria-hidden />
          {isFetching
            ? 'Проверяем…'
            : ok
              ? 'Проверить снова'
              : 'Повторить проверку'}
        </button>
      </section>
      <footer>Локальная среда · GET /health</footer>
    </main>
  )
}

createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={client}>
    {location.pathname === '/health-check' ? <Connection /> : <Account />}
  </QueryClientProvider>,
)
