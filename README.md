# CSAI 203 - Online Quiz & Auto-Grading System (Team 05) - version 2.0 (bonus state)

Team members: Youssef Khaled (202508297, representative), Abdullah Amin (202510553), Daniel Magdy (202507506), Ibrahim Arafat Yassin (202401519)

A Flask web application where instructors build question banks and timed quizzes, and students take the quizzes and get
instant auto-graded feedback. The code follows the MVC pattern (models / views / controllers).

## Run with Docker
```
docker build -t quiz-system .
docker run -p 5000:5000 -e SECRET_KEY=some-long-random-text -e SEED_DEMO_DATA=1 -v quiz-data:/data quiz-system
```
or `docker compose up --build`. Then open http://localhost:5000. `SEED_DEMO_DATA=1` adds the sample users, course and quizzes on the first start.

## Run without Docker
1. `python -m pip install -r deployment/requirements.txt`
2. (optional) sample data: `python src/seed.py`
3. `python src/app.py` and open http://127.0.0.1:5000
4. tests: `python -m pytest -q --cov=src`

Sample accounts (after seeding), password for all: `Password123`
- Instructor: m.sami@zewailcity.edu.eg
- Students: s-youssef.taha13@zewailcity.edu.eg, s-abdullah.amin@zewailcity.edu.eg

Settings come from environment variables (see `deployment/.env.example`): `SECRET_KEY`, `DATABASE_URL`, `BCRYPT_ROUNDS`.
If `SECRET_KEY` is not set, a random one is created once in `src/instance/secret_key`.
If you have an old database file from Phase 4, delete it and run the seed again (the tables changed).

## Folders
- `src/app.py`, `src/config.py`, `src/extensions.py` - Application Factory `create_app(config_name)` with Development / Testing / Production configs
- `src/models` - tables and business rules (Model, no queries)
- `src/repositories` - all database queries (Repository pattern)
- `src/services` - grading strategies, quiz rules and the adapters for bcrypt / JWT / CSV
- `src/controllers` - one sub-package with its own Blueprint for each domain: auth, courses, banks, quizzes, attempts, grading
- `src/views` - HTML templates and static files (View)
- `tests` - 116 tests: unit tests, `tests/integration` (Flask `app.test_client()` end-to-end), `tests/nfr` (load test, browser checks)
- `deployment` - requirements, schema.sql, entrypoint.sh, .env.example
- `.github/workflows/ci.yml` - tests with coverage (must be 80% or more for controllers + repositories) and Docker build

## New in v2.0 (bonus)
FR21 clone a quiz, FR22 accommodations (extra time / attempts), FR23 change password, FR24 import questions from CSV, FR25 my results.

Coverage command: `python -m pytest tests --cov=src/controllers --cov=src/repositories --cov-fail-under=80`

## Branches used for the bonus
`bonus/blueprints`, `bonus/app-factory`, `bonus/repository-pattern`, `bonus/strategy-adapter`, `bonus/req-evolution`, `bonus/integration-tests`
(see `BONUS_GIT_GUIDE.md`).
