# Хранение данных P3

Alembic применяет 0001_baseline → 0002_identity → 0003_events → 0004_discovery.
Миграция сохраняет опубликованные события и историю. Даты хранятся в timestamptz.
Перед откатом сохраните данные. Откат 0004 удаляет анкеты и новые поля, а при наличии новых административных действий или неопубликованных статусов останавливается.

```mermaid
erDiagram
  accounts ||--o{ sessions : owns
  accounts ||--o{ event_search_profiles : writes
  events ||--o{ event_search_profiles : scopes
  accounts o|--o{ event_actions : performs
  events ||--o{ event_actions : records
  events ||--o{ demo_recruitments : illustrates
```

Первичный ключ анкеты (event_id, account_id) исключает дубли даже при повторном PUT.
Удаление аккаунта каскадно удаляет его анкеты и сессии, в аудите обнуляется actor_id.
Архивация сохраняет событие и журнал. Индексы покрывают каталог по режиму, статусу
и сроку, выборки по владельцу, событию и актуальности анкеты.

Запись анкеты блокирует аккаунт FOR NO KEY UPDATE, затем событие FOR SHARE
и повторно проверяет срок. Администратор меняет событие под FOR UPDATE.
Видимость вычисляют listed_events, visible_participants и visible_teams.
Текущий состав примера равен числу записей в cohorts. В P4 нужен единый порядок
блокировок для мест, членств и обращений, включая гонку за последнее место.
