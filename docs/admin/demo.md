# Run a public demo

Demo mode turns an instance into a public demonstration: anyone who
opens it gets a private copy of a made-up law firm, signed in already,
and the copy is thrown away once they have gone. It is what the landing
page frames under "Try the demo".

Never turn it on for an instance that holds real data. A demo instance
is its own checkout, its own database role and its own `config/.env`.

## How it works

- **A database per visitor.** `DB_NAME` is the *home* database: it holds
  the schema and no data, and nothing is served from it.
  `manage.py demo_build` clones it, fills the clone with the seed data
  (`apps/demo/seed.py`) and names it `DEMO_TEMPLATE_DB`. When a visitor
  opens `/demo/start/`, PostgreSQL clones that template into a database
  of their own, and a signed cookie ties their browser to it. Every
  request runs against that database and no other.
- **No sign-in.** The visitor is signed in as the seeded administrator.
  The sign-in pages are refused.
- **Nothing leaves the server.** Mail is discarded, notifications are
  off, the payment processor is the built-in fake, and no AI provider,
  webhook or accounting connection is read from the environment. The
  pages where a visitor could name a server or paste a key (Settings >
  Integrations, Claude, Notifications and Security, and the MCP and
  OAuth endpoints) are refused, and so are the token APIs, the webhooks
  and any upload. The case builder and Accounting are off in the seed,
  and their pages and switches (Settings > Features) are refused too.
- **It ends.** A copy is dropped after `DEMO_IDLE_MINUTES` without a
  request, or `DEMO_MAX_AGE_HOURS` after it was made. At most
  `DEMO_MAX_SANDBOXES` exist at once and `DEMO_MAX_PER_ADDRESS` per
  address; when the demo is full the visitor is told to come back.
- **It is made to be framed**, by the origins in `DEMO_FRAME_ANCESTORS`
  and no others. The framing page can set the theme: see
  `static/js/demo-embed.js`.

The seed has no documents, so the case builder is switched off in it,
and no background worker runs.

## Set it up

1. A database role that may create databases, and a home database with
   the two extensions, made by the `postgres` user:

    ```bash
    sudo -u postgres psql <<'SQL'
    CREATE ROLE kosmos_demo WITH LOGIN CREATEDB PASSWORD 'change-me';
    CREATE DATABASE kosmos_demo OWNER kosmos_demo;
    SQL
    sudo -u postgres psql -d kosmos_demo \
      -c 'CREATE EXTENSION IF NOT EXISTS pg_trgm' \
      -c 'CREATE EXTENSION IF NOT EXISTS vector'
    ```

2. `config/.env`, from `config/.env.example`, with at least:

    ```ini
    DEBUG=False
    ENV=demo
    DB_NAME=kosmos_demo
    DB_USER=kosmos_demo
    DB_PASSWORD=change-me
    ALLOWED_HOSTS=demo.example.com
    CSRF_TRUSTED_ORIGINS=https://demo.example.com
    DEMO_MODE=True
    DEMO_FRAME_ANCESTORS=https://example.com
    ```

3. Build the template, and start the web service (no worker):

    ```bash
    .venv/bin/python manage.py demo_build
    ```

4. Two timers: `manage.py demo_reap` every five minutes, to drop idle
   copies, and `manage.py demo_build` nightly, so the seed's dates stay
   around today.

## Keep it current

The demo runs the code in its checkout and follows nothing by itself. To
bring it up to date with its branch, run this in the demo's checkout:

```bash
scripts/deploy-demo.sh
```

Given a commit (`scripts/deploy-demo.sh origin/dev`) it fetches and
checks that commit out instead of pulling, for a demo that is a git
worktree beside the checkout the application is deployed from; that makes
it a natural last step of the application's own deploy.

It pulls, installs the locked dependencies, runs `demo_build` and
restarts the web service (`DEMO_RESTART` names the restart command; the
default is a systemd user unit, `kosmos-demo.service`). `demo_build`
applies new migrations, and when it has applied any it drops the live
copies, which were cloned from the old schema. If the seed no longer
builds against the new models the script stops before the restart, and
visitors keep the demo they had.

The seed (`apps/demo/seed.py`) is written by hand. A new feature shows in
the demo with no data until some is added there, and
`apps/demo/tests/test_seed.py` runs the seed in the test suite, so a model
change that breaks it fails a test first. The landing page's posters are
screenshots of the demo: retake them from the landing page's repository
(`scripts/take-posters.py` there) when the app's look changes.

## Framing it

The page that frames the demo must be on the demo's own site (the same
registrable domain: `example.com` and `demo.example.com`), or the browser
withholds the demo's cookies inside the frame. The reverse proxy must not
add `X-Frame-Options` to the demo's responses; the application sends
`Content-Security-Policy: frame-ancestors` itself.

Point the frame at `/demo/start/`. It takes `theme` (`genmaicha`,
`cosmic`, `prism`), `scheme` (`light`, `dark`, `adapt`), `sky` and
`aurora` to set the look, `nav` (`vertical` for the sidebar, `horizontal`
for the top bar) to set the navigation layout, `next` for the page to
open on, and `fresh=1` to throw the visitor's copy away and start
another.
