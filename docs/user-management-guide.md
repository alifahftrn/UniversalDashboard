
# User Management Guide

## 1. Overview

User Management is the administrative module of Universal Dashboard Studio responsible for managing application users, roles, account status, passwords, administrative activity history, and session security.

## 2. Technology

- Django
- PostgreSQL
- Django Authentication
- Django Session Framework
- Role-Based Access Control
- HTML, CSS, and JavaScript
- GitHub Actions

## 3. Features

- User list and statistics
- User search and filtering
- Pagination
- Create User
- Edit User
- Role Assignment
- Activate User
- Deactivate User
- Admin Password Reset
- Activity Logs
- Session Revocation
- Read-only Django Administration

## 4. Application Roles

| Role | Responsibility |
|---|---|
| Admin | Administrative and authorized application management |
| Editor | Dataset processing, query building, and dashboard creation |
| Viewer | Viewing authorized dashboards |

Django superusers are treated as application Admins.

Application Admin membership does not automatically grant Django staff or superuser privileges.

## 5. Account Management Permissions

| Action | Superuser | Regular Admin |
|---|---|---|
| Create Editor | Yes | Yes |
| Create Viewer | Yes | Yes |
| Create Admin | Yes | No |
| Manage Editor | Yes | Yes |
| Manage Viewer | Yes | Yes |
| Manage regular Admin | Yes | No |
| Manage superuser | No | No |
| Manage Django staff | No | No |
| Manage own account | No | No |
| View Activity Logs | Yes | Yes |

Editor and Viewer accounts cannot access User Management.

Account management permissions must be enforced on the backend.

## 6. Application Routes

| Method | Route | Purpose |
|---|---|---|
| GET | /settings/ | User Management |
| GET, POST | /settings/users/create/ | Create user |
| GET, POST | /settings/users/{id}/edit/ | Edit user |
| GET, POST | /settings/users/{id}/status/activate/ | Activate user |
| GET, POST | /settings/users/{id}/status/deactivate/ | Deactivate user |
| GET, POST | /settings/users/{id}/reset-password/ | Reset password |
| GET, HEAD | /settings/activity-logs/ | Activity history |

GET requests display information or confirmation forms.

POST requests perform account mutations and require CSRF protection.

These routes are HTML application endpoints, not public API v1 endpoints.

## 7. Modal Interface

Create User, Edit User, Account Status, and Reset Password use a shared modal mechanism.

AJAX response conventions:

- 200: Form loaded successfully
- 204: Operation completed successfully
- 422: Form validation failed
- 403: Access denied

Regular HTML form submission remains available as a fallback.

## 8. Database

Internal PostgreSQL schema: app

Main tables:

- users
- users_groups
- auth_group
- auth_permission
- django_session
- audit_logs

User Management uses the custom Django User model.

The session_version field supports session revocation.

The audit_logs table stores administrative activity history.

## 9. Password Security

- Passwords must use Django password hashing.
- Password validation follows Django authentication settings.
- Plaintext passwords must never be stored in the database.
- Password hashes must not be exposed through application responses.
- Passwords and password hashes must not be recorded in audit logs.
- Database connection credentials and user passwords must use separate security mechanisms.

Password reset invalidates existing authenticated sessions when authentication is checked again.

## 10. Audit Logging

Supported actions:

- CREATE_USER
- UPDATE_USER
- CHANGE_ROLE
- ACTIVATE_USER
- DEACTIVATE_USER
- RESET_PASSWORD

Audit records contain:

- Actor ID
- Actor username
- Target ID
- Target username
- Action
- Previous role, when applicable
- New role, when applicable
- Creation timestamp

Account mutations and their audit records must be committed within the same database transaction.

If audit recording fails, the associated account mutation must be rolled back.

Unchanged account status and unchanged profile submissions do not generate unnecessary activity records.

Activity Logs are read-only through the application.

## 11. Session Revocation

Each user has a session_version value.

The value increases when the account status changes through User Management.

Session authentication incorporates the password hash and session version.

Existing sessions cannot be reused after account deactivation and reactivation.

The user must authenticate again.

Revocation does not require changing the user's password.

Other users' sessions are unaffected.

## 12. Concurrency Control

Administrative account mutations use database transactions and row-level locking.

Actor and target accounts are locked in a consistent order where applicable.

Repeated account status requests must not produce duplicate status changes or unnecessary audit records.

Concurrent profile updates follow the last successful write behavior.

## 13. Django Administration

User and Group administration is restricted to active Django superusers with staff access.

User and Group records are read-only through Django Administration.

Creation, modification, deletion, and administrative password reset must not bypass application User Management.

Maintenance of protected superuser and staff accounts requires a controlled administrative procedure.

## 14. Shared Security Rules

All project modules must:

- Check authentication before accessing protected features.
- Enforce role permissions on the backend.
- Enforce resource-level permissions.
- Use CSRF protection for session-authenticated state-changing requests.
- Avoid exposing passwords, credentials, or sensitive information.
- Follow the shared API v1 contract for business API endpoints.
- Avoid unauthorized direct modifications to account records.
- Preserve administrative audit consistency.

## 15. Required Migrations

- accounts/0003_user_session_version.py
- core/0001_initial.py

All developers must apply database migrations after receiving these changes.

## 16. Automated Testing

Run the full regression suite:

    python manage.py test --keepdb

User Management test modules:

- apps.accounts.test_user_create
- apps.accounts.test_user_edit
- apps.accounts.test_user_status
- apps.accounts.test_reset_password
- apps.accounts.test_session_revocation
- apps.accounts.test_user_concurrency
- apps.accounts.test_admin_security
- apps.core.test_audit
- apps.core.test_audit_views
- apps.core.test_audit_integration

Concurrency tests require PostgreSQL.

## 17. Developer Synchronization

Run from a clean feature branch:

    git fetch origin
    git merge origin/develop
    python -m pip install -r requirements.txt
    python manage.py migrate
    python manage.py check --database default
    python manage.py test --keepdb

Resolve merge conflicts before continuing development.

Do not delete active feature branches.

Do not commit .env files or production credentials.

## 18. Known Limitations

- Audit logging currently covers successful User Management operations.
- Historical actions before audit logging was introduced are not automatically recorded.
- Direct SQL and Django shell modifications can bypass application-level controls.
- Database-level audit immutability and retention policies require further work.
- Django Admin self-password changes are a separate authentication mechanism.
- Mandatory password changes after administrative reset are not implemented.
- Session revocation takes effect at the next authentication check and does not interrupt requests already running.
- Concurrency tests cover selected scenarios, not every possible race condition.
- Production security configuration requires separate deployment review.
- Business API integration and ETL, Data Mart, and OLAP development are outside this milestone.

## 19. References

- docs/contracts/api-standard.md
- docs/contracts/openapi-v1.yaml
- docs/contracts/shared-api-guide.md

## 20. Definition of Done

- User Management features implemented.
- Administrative permissions enforced.
- Password security implemented.
- Audit logging integrated.
- Session revocation implemented.
- Concurrency testing completed.
- Django Administration restrictions implemented.
- Database migrations included.
- Full regression suite passed.
- GitHub Actions passed.
- Documentation committed.
- Pull Request reviewed and merged into develop.
