# CSAI 203 - Online Quiz & Auto-Grading System (Team 5)

Team members: Youssef Khaled (202508297), Abdullah Amin (202510553), Daniel Magdy (202507506), Ibrahim Arafat Yassin (202401519)

A Flask web application where instructors create courses, quizzes and questions, and students take timed quizzes that are graded automatically.
Built with the MVC pattern (models / views / controllers).

## How to run
1. Install the libraries: `python -m pip install -r deployment/requirements.txt`
2. (Optional) add sample data: `python src/seed.py`
3. Start the app: `python src/app.py`
4. Open http://127.0.0.1:5000 in the browser
5. Run the tests: `pytest -q`

Sample accounts (after seeding), password for all: `Password123`
- Instructor: m.sami@zewailcity.edu.eg
- Students: s-youssef.taha13@zewailcity.edu.eg, s-abdullah.amin@zewailcity.edu.eg

If you pulled a newer version and get a database error, delete `src/quiz_system.db` and run the seed script again (tables are created automatically, but old tables are not changed).

## Folders
- `src/models` - database tables and business rules
- `src/views/templates` - HTML pages
- `src/controllers` - request handling (auth, course, quiz, attempt, grading)
- `tests` - pytest tests
- `deployment` - requirements, database schema, .env example
- `docs` - SRS, Design Document, Phase 4 report

## Phase 4 status
Implemented: FR01, FR02, FR03, FR04, FR07, FR10, FR11, FR12, FR16, FR19. Partial: FR08, FR15.
Details and the SRS traceability table are in `docs/CSAI203_Phase4_Team05_202508297.pdf`.
