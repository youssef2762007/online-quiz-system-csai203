-- Database schema of the Quiz System v2.0 (SQLite). Generated from the SQLAlchemy models in src/models.
-- The app creates these tables by itself on start; this file is only for reading or manual setup.

CREATE TABLE revoked_tokens (
	id INTEGER NOT NULL, 
	jti VARCHAR(64) NOT NULL, 
	revoked_at DATETIME, 
	PRIMARY KEY (id), 
	UNIQUE (jti)
);

CREATE TABLE users (
	id INTEGER NOT NULL, 
	full_name VARCHAR(100) NOT NULL, 
	email VARCHAR(120) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	role VARCHAR(20) NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	UNIQUE (email)
);

CREATE TABLE courses (
	id INTEGER NOT NULL, 
	course_code VARCHAR(20) NOT NULL, 
	title VARCHAR(150) NOT NULL, 
	description TEXT, 
	instructor_id INTEGER NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	UNIQUE (course_code), 
	FOREIGN KEY(instructor_id) REFERENCES users (id)
);

CREATE TABLE enrollments (
	id INTEGER NOT NULL, 
	student_id INTEGER NOT NULL, 
	course_id INTEGER NOT NULL, 
	enrolled_at DATETIME, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_student_course UNIQUE (student_id, course_id), 
	FOREIGN KEY(student_id) REFERENCES users (id), 
	FOREIGN KEY(course_id) REFERENCES courses (id)
);

CREATE TABLE question_banks (
	id INTEGER NOT NULL, 
	course_id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_bank_course_name UNIQUE (course_id, name), 
	FOREIGN KEY(course_id) REFERENCES courses (id)
);

CREATE TABLE quizzes (
	id INTEGER NOT NULL, 
	title VARCHAR(150) NOT NULL, 
	instructions TEXT, 
	time_limit_minutes INTEGER NOT NULL, 
	is_published BOOLEAN NOT NULL, 
	course_id INTEGER NOT NULL, 
	created_at DATETIME, 
	open_time DATETIME, 
	close_time DATETIME, 
	passcode VARCHAR(50), 
	max_attempts INTEGER NOT NULL, 
	passing_score FLOAT NOT NULL, 
	result_release VARCHAR(20) NOT NULL, 
	unanswered_score FLOAT NOT NULL, 
	shuffle_on BOOLEAN NOT NULL, 
	show_feedback BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(course_id) REFERENCES courses (id)
);

CREATE TABLE accommodations (
	id INTEGER NOT NULL, 
	quiz_id INTEGER NOT NULL, 
	student_id INTEGER NOT NULL, 
	extra_minutes INTEGER NOT NULL, 
	extra_attempts INTEGER NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_accommodation_quiz_student UNIQUE (quiz_id, student_id), 
	FOREIGN KEY(quiz_id) REFERENCES quizzes (id), 
	FOREIGN KEY(student_id) REFERENCES users (id)
);

CREATE TABLE questions (
	id INTEGER NOT NULL, 
	bank_id INTEGER NOT NULL, 
	course_id INTEGER NOT NULL, 
	topic VARCHAR(60) NOT NULL, 
	difficulty VARCHAR(10) NOT NULL, 
	version INTEGER NOT NULL, 
	created_at DATETIME, 
	question_text TEXT NOT NULL, 
	qtype VARCHAR(10) NOT NULL, 
	option_a VARCHAR(255), 
	option_b VARCHAR(255), 
	option_c VARCHAR(255), 
	option_d VARCHAR(255), 
	correct_option VARCHAR(1), 
	points INTEGER NOT NULL, 
	explanation TEXT, 
	expected_answer TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(bank_id) REFERENCES question_banks (id), 
	FOREIGN KEY(course_id) REFERENCES courses (id)
);

CREATE TABLE quiz_attempts (
	id INTEGER NOT NULL, 
	quiz_id INTEGER NOT NULL, 
	student_id INTEGER NOT NULL, 
	attempt_no INTEGER NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	score FLOAT, 
	max_score FLOAT, 
	started_at DATETIME NOT NULL, 
	submitted_at DATETIME, 
	auto_submitted BOOLEAN NOT NULL, 
	extra_minutes INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(quiz_id) REFERENCES quizzes (id), 
	FOREIGN KEY(student_id) REFERENCES users (id)
);

CREATE TABLE attempt_answers (
	id INTEGER NOT NULL, 
	attempt_id INTEGER NOT NULL, 
	question_id INTEGER NOT NULL, 
	question_version INTEGER NOT NULL, 
	max_points FLOAT NOT NULL, 
	position INTEGER NOT NULL, 
	option_order VARCHAR(4), 
	selected_option VARCHAR(1), 
	text_response TEXT, 
	flagged BOOLEAN NOT NULL, 
	last_saved DATETIME, 
	is_correct BOOLEAN, 
	points_awarded FLOAT NOT NULL, 
	graded BOOLEAN NOT NULL, 
	feedback TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(attempt_id) REFERENCES quiz_attempts (id), 
	FOREIGN KEY(question_id) REFERENCES questions (id)
);

CREATE TABLE question_versions (
	id INTEGER NOT NULL, 
	question_id INTEGER NOT NULL, 
	version_number INTEGER NOT NULL, 
	saved_at DATETIME, 
	question_text TEXT NOT NULL, 
	qtype VARCHAR(10) NOT NULL, 
	option_a VARCHAR(255), 
	option_b VARCHAR(255), 
	option_c VARCHAR(255), 
	option_d VARCHAR(255), 
	correct_option VARCHAR(1), 
	points INTEGER NOT NULL, 
	explanation TEXT, 
	expected_answer TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(question_id) REFERENCES questions (id)
);

CREATE TABLE quiz_questions (
	id INTEGER NOT NULL, 
	quiz_id INTEGER NOT NULL, 
	question_id INTEGER NOT NULL, 
	points INTEGER NOT NULL, 
	position INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_quiz_question UNIQUE (quiz_id, question_id), 
	FOREIGN KEY(quiz_id) REFERENCES quizzes (id), 
	FOREIGN KEY(question_id) REFERENCES questions (id)
);
