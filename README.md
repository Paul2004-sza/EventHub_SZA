# EventHub Backend API

**DTI412 – Special Topic in Application Development (Backend with Django)**
Django 5.2 + Django REST Framework backend for the *EventHub* tech-conference platform.

| Lab task | Where it is implemented |
|---|---|
| 1. Project setup & Git | `config/`, `requirements.txt`, `.gitignore`, `.env.example`, task-by-task commit history |
| 2. Email-based custom user & data models | `accounts/models.py` (`User`, `UserManager`), `events/models.py` (`Category`, `Event`, `Registration`) |
| 3. ORM tuning, `Q` and `F` queries | `events/querysets.py` (+ `tests/test_queries.py`) |
| 4. RESTful API with DRF | `events/serializers.py`, `events/views.py`, `events/urls.py`, `accounts/*` |
| 5. Postman testing | `postman/EventHub_API_Tests.postman_collection.json` |

## Quick start

```bash
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt

python manage.py migrate
python manage.py seed_demo_data     # demo admin, organizer, categories, events
python manage.py runserver
```

* API root: <http://127.0.0.1:8000/api/v1/>
* Swagger UI: <http://127.0.0.1:8000/api/docs/> (OpenAPI schema: `/api/schema/`)
* Django admin: <http://127.0.0.1:8000/admin/>

Demo accounts created by `seed_demo_data` (log in with **email**, not username):

| Role | Email | Password |
|---|---|---|
| Admin (staff) | `admin@eventhub.com` | `Admin12345!` |
| Organizer | `organizer@eventhub.com` | `Organizer12345!` |

Optional environment variables are listed in `.env.example`.

## Run the tests

```bash
python manage.py test          # 48 tests: models, ORM queries, API status codes, permissions
```

## API reference (base path `/api/v1/`)

Authentication uses JWT: `POST /auth/login/` → send `Authorization: Bearer <access>`.

| Method & path | Auth | Description | Success | Errors |
|---|---|---|---|---|
| `GET /health/` | – | Liveness probe | 200 | |
| `POST /auth/register/` | – | Create account (email, full_name, password, password_confirm) | 201 | 400 |
| `POST /auth/login/` | – | `{email, password}` → `{access, refresh}` | 200 | 401 |
| `POST /auth/refresh/` | – | Renew access token | 200 | 401 |
| `GET/PATCH /auth/me/` | user | Own profile | 200 | 401 |
| `GET /categories/` · `GET /categories/{slug}/` | – | List / retrieve | 200 | 404 |
| `POST/PUT/PATCH/DELETE /categories/…` | staff | Manage categories | 201/200/204 | 400, 403, 404, 409 (in use) |
| `GET /events/` | – | Active events: paginated, filter, search, order | 200 | |
| `POST /events/` | user | Create (organizer = token owner) | 201 | 400, 401 |
| `GET /events/{id}/` | – | Retrieve with category + organizer | 200 | 404 |
| `PUT/PATCH /events/{id}/` | organizer / staff | Update | 200 | 400, 401, 403, 404 |
| `DELETE /events/{id}/` | organizer / staff | Delete | 204 | 401, 403, 404 |
| `GET /events/budget-or-webdev/` | – | **Q objects**: price < $50 **or** category slug `webdev` | 200 | |
| `GET /events/over-capacity/` | staff | **F expression**: attendees > `max_capacity` | 200 | 401, 403 |
| `POST /events/{id}/register/` | user | Register for event | 201 | 400 (duplicate / full / inactive), 404 |
| `DELETE /events/{id}/unregister/` | user | Cancel registration | 204 | 404 |
| `GET /events/{id}/attendees/` | organizer / staff | Attendee list | 200 | 401, 403 |
| `GET /events/my-registrations/` | user | Events I joined | 200 | 401 |

**`GET /events/` query parameters:** `category=<slug>`, `organizer=<id>`, `min_price`, `max_price`,
`is_free=true`, `available=true`, `starts_after` / `starts_before` (ISO 8601), `search=<text>`,
`ordering=price|-price|start_time|title|attendee_count`, `page`, `page_size` (max 100).

**Error format** (all errors):
```json
{ "status_code": 400, "error": "Validation failed.", "details": { "end_time": ["end_time must be after start_time."] } }
```

## Design notes

* **Custom user (Task 2):** `AbstractBaseUser` + `PermissionsMixin`, `USERNAME_FIELD = "email"`, case-insensitive
  login/uniqueness, `createsuperuser` asks for email + full name. `AUTH_USER_MODEL` is set before the first migration.
* **N+1 fix (Task 3):** `Event.objects.catalog()` = `active()` + `select_related("category", "organizer")` +
  `Count("registrations")` annotation → **one SQL query** for the whole catalog. Tests assert this with
  `assertNumQueries` (list endpoint = 2 queries: count + page, regardless of rows). The attendee endpoint uses
  `select_related("user")`.
* **Q / F (Task 3):** `budget_or_webdev()` uses `Q(price__lt=50) | Q(category__slug="webdev")`;
  `over_capacity()` uses `filter(attendee_count__gt=F("max_capacity"))`; `with_available_seats()` computes
  `F("max_capacity") - F("attendee_count")` in the database.
* **Data integrity:** DB `CheckConstraint`s (`end_time > start_time`, `price >= 0`), unique `(user, event)`
  registration, `PROTECT` on category, indexes on `(is_active, start_time)` and `price`.
* **Concurrency:** registration runs in `transaction.atomic()` with `select_for_update()` so the last seat can't be oversold.
* **Security:** JWT, object-level permissions (only the organizer/staff can edit), the organizer is never taken from
  the request body, attendee e-mails are only visible to the organizer/staff, secrets come from env vars.

## Project layout

```
eventhub/
├── config/            settings, urls, error handler
├── accounts/          custom email User, register/login/me
├── events/            models, querysets, serializers, filters, views, tests, seed command
├── postman/           EventHub_API_Tests.postman_collection.json
├── docs/SUBMISSION_GUIDE.md
├── requirements.txt  manage.py  .env.example  .gitignore
```
