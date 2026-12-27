# Intern-Finder

A personal assistant that finds internships and applies by email, one company at a time.

Every day it:

1. **06:00 IST** searches about 5,000 company job boards, Hacker News, Himalayas and the DevsUnite India list.
2. Keeps full-stack, AI, backend and software internships that are remote and open to India, or in Ahmedabad or Gandhinagar.
3. Scores each job with Gemini, looks for a hiring email the company itself published, and drafts an email from `config/profile.yaml`.
4. **From 09:00, Monday to Friday** emails me the plan for the day.
5. **10:00 to 18:00** sends one email every 20 minutes, at most 10 in 24 hours, with my resume attached.

It never guesses an email address and never writes twice to the same address or company. Jobs from companies that post in
bulk, or that ask for something only I can add, wait for me.

## Run it on a computer

    cp .env.example .env          # fill it in
    podman compose up -d
    cd backend && uv sync && .venv/bin/alembic upgrade head && .venv/bin/uvicorn app.main:app --port 8000
    cd frontend && pnpm install && pnpm build && pnpm start

Tests: `cd backend && .venv/bin/python -m pytest` (needs a `jobpilot_test` database).

## Put it on Render

1. In Render choose **New > Blueprint** and pick this repo. Costs about $13 a month (server $7, database $6).
2. Fill in the values it asks for. `DRY_RUN=true` sends nothing to companies; `false` sends real emails.
3. Add the resume: open **intern-finder-api-kalp > Environment > Secret Files**, name the file `resume.b64`, and paste the
   output of `base64 -w0 config/resume.pdf`.

## Credits

The board list in `config/companies_found.csv` comes from [kalil0321/ats-scrapers](https://github.com/kalil0321/ats-scrapers)
and [job-board-aggregator](https://github.com/Riley-Dorrington/job-board-aggregator), both MIT.
Jobs come from [Himalayas](https://himalayas.app), [DevsUnite](https://devsunite.com) and Hacker News. Each job links to its source.
