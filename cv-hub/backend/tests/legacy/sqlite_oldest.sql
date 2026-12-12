CREATE TABLE cv_jd_matches (
	id INTEGER NOT NULL, 
	cv_id INTEGER NOT NULL, 
	jd_id INTEGER NOT NULL, 
	match_percentage FLOAT NOT NULL, 
	match_details TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(cv_id) REFERENCES cvs (id) ON DELETE CASCADE, 
	CONSTRAINT uq_cv_jd_match UNIQUE (cv_id, jd_id), 
	FOREIGN KEY(jd_id) REFERENCES job_descriptions (id) ON DELETE CASCADE
);
INSERT INTO "cv_jd_matches" VALUES(1,1,1,80.0,'{}','2025-01-01');
CREATE TABLE cv_reviews (
	id INTEGER NOT NULL, 
	cv_id INTEGER NOT NULL, 
	review_text TEXT NOT NULL, 
	strengths TEXT NOT NULL, 
	weaknesses TEXT NOT NULL, 
	overall_score FLOAT NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (cv_id), 
	FOREIGN KEY(cv_id) REFERENCES cvs (id) ON DELETE CASCADE
);
CREATE TABLE cvs (
	id INTEGER NOT NULL, 
	filename VARCHAR(255) NOT NULL, 
	original_filename VARCHAR(255) NOT NULL, 
	department_id INTEGER NOT NULL, 
	uploaded_at DATETIME NOT NULL, 
	file_path VARCHAR(500) NOT NULL, 
	extracted_text TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE CASCADE
);
INSERT INTO "cvs" VALUES(1,'a.pdf','a.pdf',1,'2025-01-01','/u/a.pdf',NULL);
CREATE TABLE departments (
	id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);
INSERT INTO "departments" VALUES(1,'Backend','2025-01-01');
CREATE TABLE job_descriptions (
	id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	description TEXT NOT NULL, 
	requirements TEXT NOT NULL, 
	department_id INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE CASCADE
);
INSERT INTO "job_descriptions" VALUES(1,'Dev','d','r',1,'2025-01-01','2025-01-01');
CREATE INDEX ix_departments_id ON departments (id);
CREATE INDEX ix_cvs_id ON cvs (id);
CREATE INDEX ix_job_descriptions_id ON job_descriptions (id);
CREATE INDEX ix_cv_jd_matches_id ON cv_jd_matches (id);
CREATE INDEX ix_cv_reviews_id ON cv_reviews (id);
