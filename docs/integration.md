# All4Schools timetable connection

Choose your school on the sign-in screen. If it is missing from the list, paste the address from your school's instructions or copy the browser sign-in URL. Schulplan uses the HTTPS host from that address and shows it before you enter credentials. Sign out and select the school row to change portals.

Schulplan sends the credentials directly to the selected portal over HTTPS and keeps requests on that origin. It loads your account's school and semester context before requesting the weekly timetable. It keeps the session token and timetable in memory and clears them when you sign out or close the app. Timetable dates currently use the Europe/Berlin time zone.

If the school requires another sign-in method or additional verification, use its portal in your browser. If a session expires, Schulplan returns to the sign-in screen.

Schulplan keeps one saved account at a time. When you sign in to a different portal, the existing vault stays in place unless you choose to replace it. The original Edith-Stein-Schulstiftung vault format remains readable and is tied to that portal.

## School directory

To propose a school, open a pull request editing [schools.json](../src/all4schools/schools.json). Include the school's display name, its canonical HTTPS portal root, any search aliases, and a public school or provider page identifying the portal. Submit only public directory information. The app ships with reviewed entries, and the manual URL option is available for schools awaiting an entry.

## Verify locally

Sign in and compare the current week with the school portal. Check the previous and next week and confirm that cancelled lessons are marked **Ausfall**. Select **Abmelden** in settings to verify that the app clears the timetable. Run automated tests with synthetic data as described in the [README](../README.md).
