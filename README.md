# CSAI 203 - Online Quiz & Auto-Grading System (Team 05)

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
- `src/models` - tables and business rules (Model)
- `src/views` - HTML templates and static files (View)
- `src/controllers` - request handling: auth, course, bank, quiz, attempt, grading (Controller)
- `tests` - 83 automated tests (`tests/nfr` has the load test and the browser checks)
- `deployment` - requirements, schema.sql, entrypoint.sh, .env.example
- `docs` - SRS, Design Document, Phase 4 report, Final Report, test results and screenshots
- `.github/workflows/ci.yml` - runs the tests and builds the Docker image on every push and pull request

## Status
All 20 functional requirements (FR01 - FR20) and the 5 non-functional requirements are implemented and tested.
The traceability table is in `docs/CSAI203_Phase5_Team05_202508297.pdf` (Final Report).
