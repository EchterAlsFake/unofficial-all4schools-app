# All4Schools timetable connection

Choose your school on the sign-in screen. If it is missing from the list, paste the address from your school's instructions or copy the browser sign-in URL. Planstunde uses the HTTPS host from that address and shows it before you enter credentials. Sign out and select the school row to change portals.

Planstunde sends the credentials directly to the selected portal over HTTPS and keeps requests on that origin. It loads your account's school and semester context before requesting the weekly timetable. It keeps the session token and timetable in memory and clears them when you sign out or close the app. Timetable dates currently use the Europe/Berlin time zone.

If the school requires another sign-in method or additional verification, use its portal in your browser. If a session expires, Planstunde returns to the sign-in screen.

The **Absences** screen shows the absences and late arrivals recorded for your account. Choose a day, week, semester or date range. If your school configures a day summary, Planstunde shows missed days and remaining lessons using the school's rules. **Custom range → Show full school year** uses the dates supplied by the portal. The app keeps the records in memory for the session.

## Save your sign-in

After signing in, you can save the account on this device. Choose an eight-digit PIN or passphrase to protect the vault. On supported Android and iOS devices, you can also turn on biometric unlock and keep the PIN or passphrase as a fallback. Planstunde offers biometric unlock on startup when you've enabled it. Android uses Class 3 biometrics, and iOS supports Face ID and Touch ID.

The vault encrypts the school username and password using Argon2id and AES-256-GCM. Use random digits for a PIN since someone with a copy of the vault could try guesses offline. For biometric unlock, Android Keystore or iOS Keychain protects a copy of the vault key. Android uses its no-backup directory, iOS excludes the vault directory from backups, and desktop backup tools may copy the encrypted file.

Planstunde keeps one saved account at a time. When you sign in to a different portal, the existing vault stays in place unless you choose to replace it. The original Edith-Stein-Schulstiftung vault format remains readable and is tied to that portal.

Use **Remove saved sign-in** in Settings to delete the vault. If you forget the PIN or passphrase, remove the vault and sign in with your school credentials to set it up again.

## Moving from Schulplan to Planstunde 1.0

On desktop, Planstunde imports the previous app's settings on first launch and opens the existing encrypted vault in place. On Android and iOS, the new app identifier gives Planstunde its own storage. Export your appearance settings from Schulplan before removing it, then use **Settings → Transfer settings** to import them in Planstunde. Sign in with your school credentials to set up a new vault and biometric unlock.

## School directory

To propose a school, open a pull request editing [schools.json](../src/all4schools/schools.json). Include the school's display name, its canonical HTTPS portal root, any search aliases, and a public school or provider page identifying the portal. Submit only public directory information. The app ships with reviewed entries, and the manual URL option is available for schools awaiting an entry.

## Verify locally

Sign in and compare the current week with the school portal. Check the previous and next week and confirm that cancelled lessons are marked **Ausfall**. Select **Abmelden** in settings to verify that the app clears the timetable. Run automated tests with synthetic data as described in the [README](../README.md).
