# GlowDesk: Makeup Academy Management

Bilingual (English and አማርኛ) management system for a makeup and hair academy, with light and dark themes.

## Run it

1. Install **Python 3.10 or newer** from https://www.python.org/downloads/ (on Windows, tick "Add Python to PATH").
2. Unzip the folder.
3. Windows: double-click `start_windows.bat`. Mac or Linux: `./start_mac_linux.sh` (or `python3 server.py`).
4. Open http://localhost:8000

No packages need installing. The database is created and filled with sample data on first start.
To configure, copy `.env.example` to `.env`.

## Sign-in accounts

| Role | Email | Password |
|---|---|---|
| Administrator (temporary) | `admin@glowdesk.local` | `GlowDesk2026!` |
| Instructor (sample) | `sara@glowdesk.local` | `Demo2026!` |
| Staff (sample) | `staff@glowdesk.local` | `Demo2026!` |
| Student (sample) | `maya@example.com` | `Demo2026!` |

**Before real use:** change the administrator password under *My account*. To start without sample people and
their known passwords, set `SEED_SAMPLE=false` in `.env`, then run `python server.py --reset`.
`--reset` deletes all data.

## Everyday workflow

1. Add courses and their training modules, then instructors.
2. Create a class and its weekly timetable.
3. A student applies on the website, or the office adds them.
4. Add an enrolment: the instalment plan is created automatically.
5. Record payments, attendance and skill assessments.
6. Under *Progress*, issue the certificate when fees are paid, attendance is high enough and every module is passed.

## Who can do what

| Role | Access |
|---|---|
| Administrator | Everything, including courses, staff, user accounts and settings |
| Staff | Students, classes, timetable, enrolments, fees, attendance, inventory, certificates, reports, announcements |
| Instructor | Their own classes and students: attendance, assessments, progress |
| Student | Their own profile, timetable, attendance, fees, results and certificates |

## Sign-up and approval

Anyone can create a **student** account. Instructor, staff and administrator sign-ups stay blocked until an administrator
approves them under *User accounts* (Enable). On your own computer the sign-in page shows one-click sample accounts;
they disappear once the administrator password is changed.

If you still see an old version, close any server window that is already running, start this copy and press Ctrl+F5.

## Password recovery

With `SMTP_*` set in `.env`, a reset code is emailed. Without it, the request appears in the administrator's
notifications; under *User accounts* choose *Create reset code* and give the code to the person.

## Photos

Website photos are free stock images from Shopify Burst, loaded from the internet. Check Burst's license terms
before publishing. `python tools/download_images.py` saves local copies. You can also put your own studio photos
in `static/img/`. Without a photo, a plain coloured panel is shown.

## Project layout

    server.py          start here
    glowdesk/          backend: API, rules, security, reports, sample data
    migrations/        database schema (SQLite)
    static/            frontend: pages, styles, translations, fonts
    tests/             automated tests:  python -m unittest discover -s tests
    tools/             photo downloader

Your data is in `instance/academy.sqlite3`. Stop the server and copy that file to back it up.

## Limits

- Payments are recorded by hand. Telebirr and CBE Birr are not connected to any provider.
- No SMS or push messages; notifications appear inside the application.
- Date and time boxes follow the browser's own format. Dates elsewhere are Gregorian; the Amharic dashboard also shows the Ethiopian date.
- Names and other text you type are stored as written. Courses, modules, classes, items and announcements have separate Amharic fields.
- For use on the internet, put it behind an HTTPS web server, set `COOKIE_SECURE=true` and take regular backups.

## Licenses

Application: MIT (`LICENSE`). Fonts Bodoni Moda, Manrope and Noto Sans Ethiopic: SIL Open Font License (`licenses/`).
