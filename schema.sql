CREATE TABLE school (
    id INTEGER PRIMARY KEY,
    name VARCHAR(120) NOT NULL UNIQUE
);

CREATE TABLE club (
    id INTEGER PRIMARY KEY,
    school_id INTEGER NOT NULL,
    name VARCHAR(120) NOT NULL,
    FOREIGN KEY (school_id) REFERENCES school(id),
    UNIQUE (school_id, name)
);

CREATE TABLE measurement (
    id INTEGER PRIMARY KEY,
    school_id INTEGER NOT NULL,
    club_id INTEGER NOT NULL,
    measured_at DATETIME NOT NULL,
    FOREIGN KEY (school_id) REFERENCES school(id),
    FOREIGN KEY (club_id) REFERENCES club(id)
);

CREATE TABLE student_response (
    id INTEGER PRIMARY KEY,
    measurement_id INTEGER NOT NULL,
    student_name VARCHAR(120) NOT NULL,
    grade VARCHAR(20),
    answers_json JSON NOT NULL,
    FOREIGN KEY (measurement_id) REFERENCES measurement(id)
);

CREATE INDEX ix_response_measurement
ON student_response(measurement_id);

CREATE INDEX ix_measurement_school_club_date
ON measurement(school_id, club_id, measured_at);
