# Audio/Video Backend API

A FastAPI backend for account authentication, push notifications, and audio/video calls. It uses Supabase/Postgres for application data, JWTs for API authentication, Firebase Cloud Messaging (FCM) for notifications, and ZEGOCLOUD for call room tokens.

## Features

- Email/password signup and login
- Access and refresh JWT authentication
- Password changes and account lookup
- FCM device-token registration and removal
- Push notifications to all devices for the current user
- Audio/video call creation, acceptance, decline, end, lookup, and history
- ZEGOCLOUD room tokens scoped to individual calls
- Interactive Swagger and ReDoc API documentation

## Tech Stack

- Python 3.12+
- FastAPI and Uvicorn
- Supabase/Postgres
- PyJWT
- Firebase Admin SDK
- ZEGOCLOUD token04 implementation
- Pydantic Settings

## Project Structure

```text
app/
  app.py                 # FastAPI application and router registration
  core/
    config.py            # Environment settings
    security.py          # Bearer JWT authentication
    passwords.py         # Password hashing
    tokens.py            # Access and refresh token helpers
  db/
    supabase_client.py   # Supabase service-role client
  routers/               # HTTP routes
  schemas/               # Request and response models
  services/              # Database, FCM, and ZEGOCLOUD integrations
supabase/migrations/     # Supabase table migrations
.env.example             # Environment variable template
requirements.txt         # Python dependencies
```

## Prerequisites

- Python 3.12 or newer
- A Supabase project
- A Firebase project with a service account (for push notifications)
- A ZEGOCLOUD project (for audio/video calls)

## Setup

### 1. Create and activate a virtual environment

On Windows PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 2. Configure environment variables

Copy the example file:

```powershell
Copy-Item .env.example .env
```

Set the required values in `.env`:

| Variable | Description |
| --- | --- |
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase service-role key; keep this server-side |
| `JWT_SECRET` | Secret used to sign API access and refresh tokens |
| `FIREBASE_CREDENTIALS_FILE` | Path to the Firebase service-account JSON file |
| `FIREBASE_PROJECT_ID` | Firebase project ID |
| `ZEGO_APP_ID` | ZEGOCLOUD application ID |
| `ZEGO_SERVER_SECRET` | ZEGOCLOUD server secret; it must be exactly 32 characters |

Generate a JWT secret with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Other settings, including CORS origins, token lifetimes, the ZEGOCLOUD API base, and test-push route enablement, are documented in `.env.example`.

Never commit `.env`, service-account JSON files, the JWT secret, or Supabase service-role credentials.

### 3. Apply database migrations

Run the SQL files in `supabase/migrations/` in numeric order with the Supabase SQL editor or the Supabase CLI:

```powershell
supabase db push
```

The migrations create:

- `public.users`
- `public.device_tokens`
- `public.calls`

### 4. Start the server

```powershell
uvicorn app.app:app --reload
```

The API is available at `http://127.0.0.1:8000`.

- Swagger UI: <http://127.0.0.1:8000/docs>
- ReDoc: <http://127.0.0.1:8000/redoc>
- Health check: <http://127.0.0.1:8000/health>

## API Overview

The main routes use the `/api/v1` prefix.

### Authentication

| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/api/v1/auth/signup` | Create an account and return a token pair |
| `POST` | `/api/v1/auth/login` | Log in and return a token pair |
| `POST` | `/api/v1/auth/refresh` | Exchange a refresh token |
| `POST` | `/api/v1/auth/logout` | Log out the current client session |
| `GET` | `/api/v1/auth/me` | Return the authenticated account |
| `PUT` | `/api/v1/auth/password` | Change the authenticated account password |

### Devices and Push Notifications

| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/api/v1/notifications/devices` | Register or refresh an FCM device token |
| `PATCH` | `/api/v1/notifications/devices/{token}` | Mark a device token as active |
| `DELETE` | `/api/v1/notifications/devices/{token}` | Remove a device token |
| `POST` | `/api/v1/notifications/devices/push` | Push to every device registered to the current user |
| `POST` | `/api/v1/notifications/test` | Send a test push to a supplied token; requires configuration |

Test push routes are disabled when `ENABLE_TEST_PUSH_ROUTES=false`.

### Calls

| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/api/v1/calls` | Create a call and receive a ZEGOCLOUD room token |
| `POST` | `/api/v1/calls/{call_id}/accept` | Accept a call and receive a room token |
| `POST` | `/api/v1/calls/{call_id}/decline` | Decline a call |
| `POST` | `/api/v1/calls/{call_id}/end` | End a call |
| `GET` | `/api/v1/calls/{call_id}` | Get call details |
| `GET` | `/api/v1/calls` | List call history |

Protected routes require:

```http
Authorization: Bearer <access_token>
```

## Authentication Example

Create an account:

```powershell
curl.exe -X POST "http://127.0.0.1:8000/api/v1/auth/signup" `
  -H "Content-Type: application/json" `
  -d '{\"email\":\"user@example.com\",\"password\":\"change-me\",\"full_name\":\"Example User\"}'
```

Use the returned `access_token`:

```powershell
curl.exe "http://127.0.0.1:8000/api/v1/auth/me" `
  -H "Authorization: Bearer <access_token>"
```

## Calling Flow

1. The caller creates a call with the callee's user ID and call type.
2. The backend creates the call record and mints a ZEGOCLOUD token for the caller.
3. Registered FCM devices for the callee receive an incoming-call notification.
4. The callee accepts the call to receive a room token.
5. Both participants join the ZEGOCLOUD room using their room-scoped tokens.
6. Either participant ends the call.

ZEGOCLOUD room tokens are valid for `ZEGO_TOKEN_TTL_SECONDS` and include room-specific login and publish privileges.

## Development Notes

- CORS is restricted to origins configured in `CORS_ORIGINS`.
- The backend uses the Supabase service-role key; never expose it to a client.
- Supabase Row Level Security is enabled on application tables, and normal database access is handled by the backend.
- Passwords are hashed with scrypt rather than stored in plain text.
- Access tokens are short-lived; refresh tokens can request a new token pair.
- Logout is stateless for JWTs and only removes the caller's device registrations when performed through the device API.

## Troubleshooting

- **Supabase not configured:** set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`.
- **JWT secret missing:** set `JWT_SECRET` to a strong random value.
- **Firebase push unavailable:** set `FIREBASE_CREDENTIALS_FILE` or `GOOGLE_APPLICATION_CREDENTIALS`.
- **ZEGO call unavailable:** set `ZEGO_APP_ID` and a 32-character `ZEGO_SERVER_SECRET`.
- **Missing tables:** apply all SQL migrations in `supabase/migrations/`.
