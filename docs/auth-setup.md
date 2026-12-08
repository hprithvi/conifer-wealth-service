# Login setup (Supabase email OTP)

Users log in with their email address and a 6-digit code. There are no passwords. These settings
live in the Supabase dashboard, not in code, so set them once per environment.

## 1. Create the project

- Region: **Mumbai (ap-south-1)**, so user data stays in India.
- Copy the project URL and anon key into `frontend/.env.local` (`VITE_SUPABASE_URL`,
  `VITE_SUPABASE_ANON_KEY`) and the root `.env` (`SUPABASE_URL`, `SUPABASE_ANON_KEY`).

## 2. Make the email send a code, not a link

Authentication → Email Templates → **Magic Link**. Replace the body so it shows the code:

```html
<h2>Your Conifer login code</h2>
<p>Enter this code to log in. It expires in 10 minutes.</p>
<p style="font-size:28px;letter-spacing:6px"><strong>{{ .Token }}</strong></p>
<p>If you didn't ask for this, you can ignore this email.</p>
```

The app calls `verifyOtp` with the code; if the template still sends `{{ .ConfirmationURL }}`,
users get a link instead and the code screen won't work.

## 3. Code lifetime and limits

Authentication → Providers → Email:

- **Email OTP expiration:** 600 seconds (10 minutes).
- **Email OTP length:** 6.
- Authentication → Rate Limits: keep the email limit; the app also blocks resends for 60 seconds.

## 4. Fast, reliable delivery (the 30-second target)

Supabase's built-in email is rate-limited and meant for testing. For real users, set
Authentication → SMTP Settings to a proper sender:

- Provider: Amazon SES (Mumbai region) or Resend.
- Sender: `login@coniferwealth.in`.
- Add the provider's SPF, DKIM and DMARC DNS records for `coniferwealth.in`, otherwise codes
  land in spam.
- SMTP credentials go only into the Supabase dashboard, never into this repository.

## 5. Redirect URLs

Authentication → URL Configuration: set the Site URL to `https://coniferwealth.in` and add
`http://localhost:5173` for local development.

## How the server checks logins

The browser sends its Supabase access token as `Authorization: Bearer …`. The API verifies the
signature against Supabase's public keys (`/auth/v1/.well-known/jwks.json`), plus expiry, issuer
and audience (`backend/conifer/api/auth.py`). No shared secret is stored on the server.
