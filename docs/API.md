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
Для event доступ другим закрыт до появления активных анкет P3. Закрытый и
отсутствующий профиль возвращают одинаковый 404.
