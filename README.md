# Delta Learning Management System (DLMS)

A cybersecurity-awareness LMS built with Django 5.2 and Bootstrap 5. Administrators build courses, lessons and
quizzes; learners work through them, take a graded final quiz and download a PDF certificate that anyone can verify.

* Two roles only: **Administrator** and **Student**
* Navy/cyan UI with a **light / dark toggle**, responsive sidebar layouts, Chart.js dashboards
* Server-side grading (correct answers never reach the browser), timed quizzes, attempt limits
* ReportLab certificates (landscape A4, unique ID, QR code) and a public verification page
* Extras inspired by the Pretexta reference project: **XP, levels, badges and a leaderboard**, **training groups with
  assignments and due dates**, **notifications**, and a **security glossary**
* SQLite for development, PostgreSQL-ready. Bootstrap, Bootstrap Icons and Chart.js are vendored (no CDN needed).

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # then edit it
python manage.py migrate
python manage.py createsuperuser                       # the first administrator
python manage.py seed_sample_content                   # optional: glossary + 2 complete courses with quizzes
python manage.py runserver
```

Open http://127.0.0.1:8000/ and log in with the superuser (superusers are always administrators).
Learners sign up themselves at `/accounts/register/`. Password-reset emails print to the terminal by default.

Run the tests (93 tests, including the full 19-step workflow from the brief):

```bash
python manage.py test
```

## Project layout

| App | Responsibility |
|---|---|
| `config` | settings, root URLs |
| `common` | shared form mixin, decorators, validators, private storage, template tags, test helpers |
| `accounts` | custom `User` (role), e-mail-or-username login, registration, profile, admin user management |
| `courses` | `Course`, `Lesson`, `CourseMaterial`, public catalogue, protected file downloads, admin course/lesson CRUD |
| `enrollments` | `Enrollment`, `LessonProgress`, progress rules (`services.py`), learner pages, admin enrollment management |
| `assessments` | `Quiz`, `Question`, `AnswerOption`, `QuizAttempt`, `UserAnswer`, grading (`services.py`), quiz authoring |
| `certificates` | `Certificate`, eligibility + PDF rendering (`services.py`), downloads, public verification |
| `engagement` | XP events, badges, notifications, leaderboard, glossary |
| `groups` | training groups, course assignments with due dates, reminder command |
| `dashboard` | home/about, student and admin dashboards, reports + CSV export |

Business rules live in each app's `services.py`; views stay thin. See `docs/ARCHITECTURE.md` for the design notes.

## How the key rules work

* **Progress** = completed lessons / total lessons x 100. Lessons must be completed in order unless the admin turns off
  *enforce lesson order* for a course. Optional lessons never block the quiz.
* **Statuses** shown to learners: Not Started, In Progress, Awaiting Quiz, Completed (no quiz), Quiz Passed, Certificate
  Available. They are derived from real data, never stored as free text.
* **Quiz access** requires enrollment, a published course and quiz, and all *required* lessons completed.
  Grading is done in `assessments/services.py`; the quiz page only ever receives option IDs and text.
  A timed quiz has a server-side deadline (plus a short grace period, `QUIZ_SUBMIT_GRACE_SECONDS`); a late submission
  scores zero and is flagged. An abandoned expired attempt still counts toward the limit.
  The result page shows which answers were right or wrong but not the correct answer, so retries stay fair.
* **Certificates** are issued automatically on a passing attempt when enrolled + required lessons done + passed. Database
  constraints guarantee one certificate per learner per course. If PDF rendering ever fails the pass is still recorded;
  the learner (or an admin) can generate it from the Certificates page.
* **Files**: thumbnails are public (`media/`). Lesson resources, course materials and certificate PDFs live in
  `private_media/` and are streamed only by permission-checked views. Uploads are checked for extension, size and
  file signature.

## Administration cheat-sheet

1. **Courses > Add course**, then add lessons (text, video URL, file) on the course page and reorder with the arrows.
2. **Quizzes**: create the quiz from the course page, add MCQ / True-False questions, then publish it.
3. **Publish** the course (it needs at least one lesson). **Archive** instead of deleting once learners are enrolled.
4. **Enrollments > Enroll / assign** for one or many learners, or use **Training groups** to assign a course (with a due
   date) to a whole team. Members added later are enrolled automatically.
5. **Reports** shows completion, quiz performance and activity; export the course table as CSV.

Run `python manage.py send_assignment_reminders --days 3` daily (cron) to notify learners whose assigned course is due soon
or overdue. It never sends the same reminder twice.

## Production notes

* Set `DJANGO_DEBUG=0`, a long random `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`.
  With DEBUG off the app enables HTTPS redirect, secure cookies and HSTS (`python manage.py check --deploy` is clean
  apart from the optional HSTS-preload notice).
* PostgreSQL: `pip install "psycopg[binary]"`, set `DB_ENGINE=postgresql` and the `DB_*` variables, then `migrate`.
* Run behind gunicorn plus a reverse proxy. `python manage.py collectstatic` once; WhiteNoise serves static files.
  Serve `media/` (thumbnails only) from the proxy. **Never** expose `private_media/`.
* Back up the database and `private_media/`. Certificate PDFs can be regenerated from the database if lost
  (Certificates > Regenerate).
* The standard PDF fonts cover Latin names. For other scripts (for example Bengali) set `CERTIFICATE_FONT_PATH` to a TTF font.
* Consider adding login rate-limiting (for example `django-axes`) and a Content-Security-Policy header for a public deployment.

## Known limits (by design for this version)

* Question types are MCQ and True/False only; one quiz per course.
* Video is by URL (YouTube, Vimeo or direct mp4/webm), not uploaded files.
* Lesson text is plain text with paragraphs (no HTML), which keeps content safe from script injection.
* No payments, SCORM, live sessions or enterprise SSO.
