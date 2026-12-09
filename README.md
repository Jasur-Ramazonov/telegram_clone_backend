# Telegram Clone Backend

A backend for a Telegram-style messenger, built with Django, Django REST Framework and Django Channels. It provides phone-number based registration and JWT authentication, REST endpoints for users, chats, messages and contacts, and a WebSocket endpoint that delivers chat messages in real time.

This is a learning project in an early state (see [Limitations](#limitations)).

## Tech stack

Versions are taken from `requirements.txt`.

- Python 3.13 (declared in `Pipfile`)
- Django 6.0.2
- Django REST Framework 3.16.1
- djangorestframework-simplejwt 5.5.1 (JWT authentication, token blacklist)
- Django Channels 4.3.2 with Daphne 4.2.1 (ASGI server, WebSockets)
- PostgreSQL via psycopg2 2.9.11
- drf-spectacular 0.29.0 (OpenAPI schema, Swagger UI, ReDoc)
- django-cors-headers 4.9.0
- phonenumbers 9.0.22, Pillow 12.1.0, python-dotenv 1.2.1

## Features

- Sign up with a phone number; a 4-digit confirmation code is generated (valid for 2 minutes), verified and can be re-sent.
- Complete the profile (first name, last name, username, password, birth date) and upload or delete a profile photo (jpeg, jpg, png).
- Log in with phone number and password; receive a JWT access/refresh pair. Refresh, logout (refresh token blacklist), reset password and forgot password endpoints.
- Search users, look up a user by username, manage contacts.
- Create, list and delete one-to-one chats; create, list, update and delete messages.
- Real-time message delivery over a WebSocket connection authenticated with a JWT passed in the query string.
- Interactive API documentation generated from the code.

## Project structure

```
config/          Django project: settings, root URLs, ASGI entry point
authentication/  Custom User model (UUID primary key), confirmation codes, auth endpoints
telegram/        Chat, Message and Contact models, REST views, WebSocket consumer,
                 JWT WebSocket middleware, WebSocket routing
shared/          Abstract BaseModel (UUID id, created_time) and regex validators
```

HTTP requests are handled by Django; WebSocket connections go through `telegram.middleware.CustomMiddleware`, which reads the `token` query parameter, validates it and puts the user into the connection scope, and are then routed by `telegram/routing.py` to `ChatConsumer`.

Data model: `User` (phone number, username, photo, birth date, auth status), `UserConfirmation` (code, expiry), `Chat` (creator, user; unique pair), `Message` (sender, receiver, chat, body, is_read), `Contact` (owner, contact; unique pair).

## REST API

The default permission is `IsAuthenticated`. Authentication classes are DRF `TokenAuthentication` and simplejwt `JWTAuthentication` (`Authorization: Bearer <access token>`). Only the endpoints marked "public" below allow anonymous access.

Authentication, mounted under `/auth/`:

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/auth/signup/` | Register with `phone_number`; returns the user id and tokens (public) |
| POST | `/auth/verify-code/` | Verify the confirmation code (`code`) |
| GET | `/auth/resend-verify-code/` | Generate a new code if none is currently valid |
| PUT/PATCH | `/auth/update/` | Fill in profile data and password |
| PUT, DELETE | `/auth/upload/` | Upload (`photo`) or delete the profile photo |
| POST | `/auth/login/` | Log in with `phone_number` and `password` (public) |
| PUT | `/auth/reset-password/` | Set a new password |
| POST | `/auth/forgot-password/` | Send a confirmation code to a phone number; always answers the same way and returns no tokens (public, rate limited) |
| POST | `/auth/forgot-password/confirm/` | Set a new password with `phone_number`, `code` and `password`; the code is single-use; returns JWT tokens (public, rate limited) |
| POST | `/auth/refresh-token/` | Refresh the access token (simplejwt) |
| POST | `/auth/logout/` | Blacklist the refresh token (read from the `refresh_token` cookie) |
| GET | `/auth/me/` | Current user |

Chats, messages, contacts and users, mounted under `/telegram/`:

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/telegram/get-user/` | Find a user by `username` |
| POST | `/telegram/search-users/` | Search users by `searched_word` (username or first name) |
| POST | `/telegram/create-chat/` | Create a chat (`creator`, `user`) |
| GET | `/telegram/list-chat/` | First names of the users the current user has chats with |
| POST | `/telegram/check-chat/` | Check whether a chat exists with `user_id` |
| POST | `/telegram/create-message/` | Create a message |
| PUT/PATCH | `/telegram/update-message/<uuid>/` | Update own message |
| DELETE | `/telegram/delete-message/<uuid>/` | Delete own message |
| GET | `/telegram/list-message/<chat uuid>/` | List messages of a chat |
| POST | `/telegram/create-contact/` | Add a contact |
| DELETE | `/telegram/delete-contact/<uuid>/` | Remove a contact |

Documentation: `/api/schema/` (OpenAPI), `/api/docs/swagger/` (Swagger UI), `/api/docs/redoc/` (ReDoc). Django admin is at `/admin/`.

## WebSocket API

Route: `chat/<chat_id>/` (the pattern is not anchored to a prefix), for example `ws://localhost:8000/chat/<chat uuid>/?token=<access token>`.

On connect, the consumer loads the chat, joins the channel-layer group `user_<current user id>` and accepts the connection.

Client to server: a JSON text frame. The server adds `sender` (the authenticated user) and `chat_id` (from the URL) and validates the payload with `MessageSerializer`, so the client must send at least:

```json
{ "body": "Hello", "receiver": "<receiver user uuid>" }
```

The message is saved to the database and forwarded to the group `user_<receiver id>`.

Server to client:

```json
{ "message": "Hello", "user": "<sender user uuid>" }
```

The channel layer is `channels.layers.InMemoryChannelLayer`, so it works within a single server process only.

## Setup

Requirements: Python 3.13 and a PostgreSQL server that accepts SSL connections (the database settings force `sslmode=require`).

1. Create a virtual environment and install dependencies:

   ```
   python -m venv .venv
   .venv\Scripts\activate        # Windows; use source .venv/bin/activate on Linux/macOS
   pip install -r requirements.txt
   ```

2. Create a `.env` file in the project root (it is git-ignored). Variables read by `config/settings.py`:

   ```
   SECRET_KEY=<django secret key; also used as the JWT signing key>
   DEBUG=<see note below>
   DB_NAME=
   DB_USER=
   DB_PASSWORD=
   DB_HOST=
   ```

   The database port is fixed to 5432 in the settings. `DEBUG` is read as a string, so any non-empty value (including `False`) enables debug mode; leave it unset or empty to disable it.

3. Apply migrations and run the server:

   ```
   python manage.py migrate
   python manage.py runserver
   ```

   Because `daphne` is in `INSTALLED_APPS`, `runserver` serves both HTTP and WebSocket traffic through ASGI. Alternatively run `daphne config.asgi:application`.

   `ALLOWED_HOSTS` and the CORS origins in `config/settings.py` are hard-coded (localhost, `http://localhost:3000` and an ngrok address); edit them for your environment.

   The settings reference a `static/` directory (`STATICFILES_DIRS`). If it does not exist, create it to avoid a Django warning.

## Tests

`authentication/tests.py` covers the forgot-password flow (no tokens leaked, same answer for unknown numbers, wrong, expired and reused codes, weak password, rate limiting). Run it with:

```
python manage.py test authentication
```

It needs the same PostgreSQL configuration as the app. `telegram/tests.py` and `shared/tests.py` are still empty Django templates.

## Limitations

- The confirmation code is not sent by SMS; it is printed to the server console.
- Test coverage is limited to the forgot-password flow. No Docker configuration or CI.
- Several endpoints (chat creation and deletion, message creation, message listing) do not check that the current user belongs to the chat, and the WebSocket consumer does not verify chat membership.
- `/telegram/delete-chat/` is routed without an id parameter, so the destroy view cannot resolve a chat; it is not documented above as a working endpoint.
- `ChatConsumer.disconnect` references an attribute that is never set (`self.receiver`), so disconnect handling is incomplete.
- Known security issues, not yet fixed:
  - The WebSocket middleware sets `AnonymousUser` for a missing or invalid token and the consumer does not reject it.
  - Sign-up issues tokens before the phone number is verified, and `auth_status` is not enforced elsewhere.
  - `CORS_ALLOW_ALL_ORIGINS` is enabled together with `CORS_ALLOW_CREDENTIALS`.
- The project has only a few commits and is a work in progress.
