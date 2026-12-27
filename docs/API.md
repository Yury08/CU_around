# Контракт API

В P1 браузер запрашивает `GET /health` на том же origin. Web проксирует запрос к API.
Авторизация не требуется. Ответ JSON с заголовком `Cache-Control: no-store`.

| HTTP | Тело | Условие |
| --- | --- | --- |
| 200 | `{"status":"ok"}` | PostgreSQL отвечает на SQL-запрос и Redis отвечает на PING |
| 503 | `{"status":"unavailable"}` | Ошибка или тайм-аут хотя бы одной зависимости |

У сервера общий лимит 3 секунды на проверку. Клиент ждёт до 5 секунд.
Клиент показывает загрузку, успешный ответ или ошибку с ручным повтором.
Не раскрываем адреса, настройки и исключения. Mailpit проверяется отдельно
при запуске окружения, для ответа API почтовый сервер не нужен.

FastAPI публикует схемы HealthOk и HealthUnavailable с обязательным полем
status (литералы ok и unavailable соответственно) в `/openapi.json`.
CI сверяет с ними типы клиента. Прикладные ресурсы следующих этапов
будут иметь префикс `/api/v1`.

## P2 · /api/v1

Все ответы приватные, без кэширования. Ошибки содержат detail.code и detail.message.
GET /auth/config возвращает demo и domain. POST /auth/demo принимает alias
(student, captain, admin) только локально в demo. POST /auth/telegram принимает
init_data только вне demo. В ответе token для Authorization Bearer на 12 часов.
POST /auth/logout отзывает текущую сессию. DELETE /me удаляет аккаунт и сессии.
POST /auth/email принимает email, POST /auth/verify — email и строку code.
GET /me доступен владельцу до подтверждения. PUT /me принимает name, degree
(bachelor или master), course, visibility (event, students, hidden), bio.
GET /profiles/{id} возвращает только публичные поля подтверждённому зрителю.
Для event доступ другим открыт только в контексте события с активной анкетой. Закрытый и
отсутствующий профиль возвращают одинаковый 404.

## P3 · Публикация и открытие по ссылке

В P3 все запросы требуют действующей сессии и подтверждённой почты.
GET /api/v1/me возвращает can_publish_events. Право выдаёт сервер только
тестовому администратору в локальном demo. Клиент не может назначить роль.

- POST /api/v1/events публикует событие и возвращает карточку с UUID (201).
  Поля title, theme и description обязательны. min_size и max_size по умолчанию
  4 и 5. Необязательный recruitment_deadline передаётся с часовым поясом.
- GET /api/v1/events/{id} возвращает опубликованную карточку в пределах режима
  зрителя. Архив и неизвестный UUID дают одинаковый 404.
- POST /api/v1/events/{id}/archive снимает публикацию (204).
- Административные действия записываются с UUID исполнителя и временем в той же
  транзакции. Клиентская ссылка /events/{id} сохраняется при входе и проверке почты.

## P3 · Каталог и подбор

Префикс /api/v1. Везде требуется подтверждение почты. Списки возвращают
{items, total}, принимают limit (1–50, по умолчанию 12), offset (от 0) и q
(до 100 знаков, подстрока без учёта регистра). total учитывает видимость и фильтры.

- GET /events — публикации по ближайшему сроку набора, затем по новизне.
  Поиск по названию, теме, организатору и категории. GET /events/{id} и строки
  каталога содержат поля ввода, id, published_at, status (published или cancelled),
  recruitment_open (bool), team_count, participant_count, my_status (статус своей
  анкеты или null). Черновики видны только администратору в GET /events?drafts=true.
  GET /events/{id} для него также открывает draft. Архив недоступен всем.
- Администратор создаёт событие через POST /events и заменяет через PUT /events/{id}.
  К прежним полям добавлены organizer, category, format (строки до 120), restrictions
  (до 1000), source_url, registration_url (HTTPS до 500 или null), external_id (до 120),
  origin (manual по умолчанию, до 80), participation (team по умолчанию или individual),
  starts_at, ends_at, registration_deadline, checked_at (даты с зоной или null),
  recommended_roles, required_roles (массивы до 12 строк по 48), mixed_courses
  и single_team (bool, оба true по умолчанию), status (draft или published по умолчанию).
  Для individual размеры 1 и 1, без ролей и набора. Опубликованное нельзя вернуть
  в черновик. POST /events/{id}/cancel отменяет публикацию с сохранением карточки
  со статусом cancelled (204). Отменённое можно архивировать, нельзя изменить.
- GET /events/{id}/teams — открытые наборы. Поля id, name, idea, filled, capacity,
  roles (открытые), skills, goal, hours (часов в неделю), deadline (дата или null),
  reasons (массив строк). В P3 только чтение вымышленных наборов demo.
- GET /events/{id}/participants — активные анкеты. Поля id (UUID владельца), name,
  degree, course, role, additional_roles, skills, goal, hours, description, portfolio,
  reasons. GET /events/{id}/participants/{uid} применяет те же ограничения.
  Оба списка принимают role, skill (можно повторять), goal, hours (минимум), course,
  degree. Для команд курс и ступень относятся к одному участнику демосостава.
- GET /events/{id}/me — своя анкета или null. PUT /events/{id}/me сохраняет и
  возвращает только поля анкеты. role (до 48), additional_roles и skills
  (до 12 строк по 48), goal (до 120), hours (1–168 или null), description
  (до 800), portfolio (HTTPS до 500 или null), status (draft, active, paused,
  closed). Строки по умолчанию пусты, массивы пусты. Для активации нужны роль,
  заполненный и не скрытый профиль, открытый набор. Допустимы draft → active,
  active → paused, paused → active, закрытие из любого состояния и повторный старт
  после closed. Начать можно с draft или active. PUT с тем же статусом редактирует анкету. Скрытие профиля ставит
  активные анкеты на паузу. После окончания набора владелец видит статус closed.
  Ошибки перехода и закрытого набора дают 409, ошибки полей 422.

Поиск по тексту охватывает имя или название, описание или идею, роли, навыки и цель.
Для нескольких skill нужны все перечисленные навыки. Сравнение без учёта регистра.
После фильтров сервер использует предпочтения из запроса и активной анкеты зрителя.
Веса MatchWeights в app/config.py дают 5 за роль, 2 за каждый общий навык, 3 за цель
и 1 за достаточное время. При равенстве выше свежие записи, затем сортировка по UUID.
Отсутствующее значение баллов не даёт. Причины совпадения указаны в reasons.

## P4 · Команды и обращения

Префикс /api/v1, подтверждённая сессия. Списки {items,total}, limit и offset как в P3.
Ошибки как в P2, 409 при конфликте, после него перечитать данные.

- POST /events/{event_id}/teams (201), PUT /teams/{id} (200) принимают
  name (1–80), idea (1–500), goal (1–120), captain_role (1–48), roles (массив
  открытых мест по 1–48, повторы разрешены, по умолчанию []), skills (как в P3),
  hours (как в P3), description (до 1000), logo_url (HTTPS или null),
  chat_url (https://t.me/... или null), recruiting (bool, по умолчанию true).
  Необязательные строки по умолчанию пусты, ссылки и hours null. Вернуть TeamDetail.
- GET /teams/{id} возвращает TeamDetail. Все поля ввода и поля выдачи P3,
  event_id, event_title, registration_url, registration_deadline, min_size,
  is_captain, is_member, recruitment_open, archived, ready, registered,
  needs_review (флаги), issues (строки), members (массив {id,name,degree,course,
  role,captain,username}, id аккаунта, captain bool, username без @ или null).
  Вне состава members пуст, chat_url null. GET /me/teams — список TeamDetail.
- POST /teams/{id}/leave, /remove и /transfer (у двух последних тело {user_id}),
  /disband (тело {confirm:true}), /register (личная отметка капитана) дают 204.
- POST /teams/{id}/requests с {role,comment?,candidate_id?} создаёт отклик
  либо приглашение при наличии candidate_id (UUID активной анкеты). Комментарий
  до 300 знаков. Возвращает обращение (201, при существующем ожидающем 200).
  GET /me/requests — список обращений студента и капитана, фильтр team_id.
  Поля id, team_id, team_name, event_id, candidate_id, candidate_name,
  direction (application или invitation), role, comment, status (pending,
  accepted, rejected, withdrawn, expired), incoming (bool для зрителя).
  POST /requests/{id}/{accept|reject|withdraw} без тела даёт 204.
- GET /me/contact возвращает {username,share} (строка без @ или null и bool).
  PUT /me/contact принимает и возвращает те же поля. По умолчанию share=true.
  Контакт доступен только действующим участникам общей команды при согласии.
