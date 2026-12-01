# All4Schools timetable connection

Schulplan connects to the Edith-Stein-Schulstiftung portal. Enter the username and password for your own student account in the app. The app sends them over HTTPS directly to the school portal. It keeps the session token and timetable in memory and clears them when you sign out or close the app.

The app uses the username and password flow identified in the portal's [sign-in client](https://edith-stein-schulstiftung.a4.school/Scripts/app/login/login-bundle.js). It loads your account's school and semester context before requesting the weekly timetable. Lesson times are shown in the school's timezone. Grades are available as fictional records in demo mode.

If the school requires additional verification or the portal rejects the sign-in, use **Schulportal öffnen**. If a session expires, the app takes you back to the sign-in screen.

## Verify locally

Sign in and compare the current week with the school portal. Check the previous and next week and confirm that cancelled lessons are marked **Ausfall**. Select **Abmelden** in settings to verify that the app clears the timetable. Run automated tests with synthetic data as described in the [README](../README.md).
