"""Demo mode: a public instance where every visitor works in a private,
throwaway copy of a seeded database. Installed only when DEMO_MODE is on
(config/settings.py). The record is docs/admin/demo.md."""

# The seeded user every visitor is signed in as (seed.py, middleware.py).
DEMO_USER_EMAIL = "demo@kosmos.example"
