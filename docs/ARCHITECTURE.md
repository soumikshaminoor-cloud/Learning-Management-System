# Architecture notes

Produced with a lightweight system-design pass: clarify, estimate, design, weigh trade-offs, stress-test.

## 1. Requirements (from the brief)
Functional: two roles; course/lesson authoring; enrollment (self + admin-assigned); ordered lessons with progress;
timed MCQ/TF quizzes with attempt limits; PDF certificates with QR verification; dashboards, reports.
Additions chosen with the product owner: XP/badges/leaderboard, training groups + assignments, notifications, glossary.
Non-functional: server-side authority for grading and access, private files, simple operations (one process + one DB).
Out of scope: SCORM, payments, video hosting, SSO, real-time features.

## 2. Estimates (order of magnitude)
Target: an organisation of up to ~10,000 learners. 10,000 learners x ~5 courses x ~8 lessons = ~400k lesson-progress rows;
quiz attempts ~50k/year; certificates ~20k. Peak load is "everyone takes the quiz after a training deadline":
~500 concurrent users is roughly 50-100 requests/second, comfortably within one Django process group on PostgreSQL.
Storage: certificate PDFs ~15 KB each, so ~300 MB for 20k certificates.

## 3. Design
A modular monolith: one Django project, one app per bounded context, business rules in `services.py`.
No queue or cache is needed at this scale; every hot read path (dashboards) uses a fixed number of queries
(`enrollments.services.annotate_enrollments`) instead of per-row queries.

```
Browser -> Django views (thin) -> services (rules) -> ORM -> SQLite/PostgreSQL
                                     |-> private_media/ (resources, certificate PDFs)
```

Data model highlights (constraints do the heavy lifting):

| Rule | Enforced by |
|---|---|
| One enrollment per learner/course | `UniqueConstraint(user, course)` |
| One completion row per lesson | `UniqueConstraint(user, lesson)` |
| One certificate per learner/course, one per attempt | `UniqueConstraint(user, course)` + `OneToOne(quiz_attempt)` |
| Exactly one correct option per question | partial unique index (`is_correct = true`) + form validation |
| Only one open attempt per learner/quiz | partial unique index (`submitted_at IS NULL`) |
| XP and notifications are idempotent | unique `(user, ref_key)` / `(user, dedupe_key)` |

## 4. Trade-offs
* **Synchronous PDF generation**: ReportLab renders in tens of milliseconds, so a queue would add moving parts for no gain.
  Failure is isolated: the pass is saved first, the certificate can be retried from the UI.
* **Derived statuses** instead of stored ones: no stale data; cost is one bulk annotation per page.
* **Per-enrollment row lock** (`select_for_update`) when starting an attempt, so parallel requests cannot exceed the attempt
  limit. It is a no-op on SQLite and effective on PostgreSQL; unique constraints back it up on both.
* **Private media behind views** rather than signed URLs: simplest correct option for one server; move to object storage +
  pre-signed URLs if the app is scaled out across hosts.
* **Server-owned quiz deadline**: the browser timer is cosmetic; late submissions are graded as zero.

## 5. Stress tests (what happens when...)
* Double-click on "Submit quiz" or "Enroll": idempotent services and unique constraints produce a single result.
* Two tabs start the same quiz: the open attempt is resumed, not duplicated.
* Learner stops mid-quiz: after the deadline the attempt is closed as used when they next start; without a time limit it
  can be resumed indefinitely.
* Question edited after attempts exist: stored per-answer results and the attempt's total-marks snapshot keep history intact.
* PDF fails to render: pass recorded, certificate pending, learner/admin can retry.
* Admin unpublishes a course: enrolled learners keep their records but cannot open it until it is republished.

## 6. Scaling path
1. PostgreSQL + gunicorn workers (first step, config only).
2. Object storage (S3-compatible) for `private_media`, pre-signed URLs.
3. Move reminders and report exports to a task queue; cache the public course catalogue.
4. Read replica for reports if admin analytics grow heavy.
