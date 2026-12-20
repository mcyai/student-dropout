-- Student dropout database

CREATE SCHEMA staging;

-- raw CSV
CREATE TABLE staging.students_raw (
    row_no integer GENERATED ALWAYS AS IDENTITY,
    marital_status text, application_mode text, application_order text, course text,
    daytime_attendance text, previous_qualification text, previous_qualification_grade text,
    nationality text, mother_qualification text, father_qualification text,
    mother_occupation text, father_occupation text, admission_grade text, displaced text,
    special_needs text, debtor text, tuition_fees_up_to_date text, gender text,
    scholarship_holder text, age_at_enrollment text, international text,
    sem1_credited text, sem1_enrolled text, sem1_evaluations text, sem1_approved text,
    sem1_grade text, sem1_without_evaluations text,
    sem2_credited text, sem2_enrolled text, sem2_evaluations text, sem2_approved text,
    sem2_grade text, sem2_without_evaluations text,
    unemployment_rate text, inflation_rate text, gdp text, target text
);

-- lookups (keys = codes in the CSV)
CREATE TABLE marital_statuses (marital_status_id smallint PRIMARY KEY, name text NOT NULL UNIQUE);
INSERT INTO marital_statuses VALUES (1, 'Single'), (2, 'Married'), (3, 'Widower'),
    (4, 'Divorced'), (5, 'Facto union'), (6, 'Legally separated');

CREATE TABLE nationalities (nationality_id smallint PRIMARY KEY, name text NOT NULL UNIQUE);
INSERT INTO nationalities VALUES (1, 'Portuguese'), (2, 'German'), (6, 'Spanish'),
    (11, 'Italian'), (13, 'Dutch'), (14, 'English'), (17, 'Lithuanian'), (21, 'Angolan'),
    (22, 'Cape Verdean'), (24, 'Guinean'), (25, 'Mozambican'), (26, 'Santomean'),
    (32, 'Turkish'), (41, 'Brazilian'), (62, 'Romanian'), (100, 'Moldovan'), (101, 'Mexican'),
    (103, 'Ukrainian'), (105, 'Russian'), (108, 'Cuban'), (109, 'Colombian');

-- evening depends on the course (3NF)
CREATE TABLE courses (
    course_id smallint PRIMARY KEY,
    name      text    NOT NULL UNIQUE,
    evening   boolean NOT NULL
);
INSERT INTO courses VALUES
    (33, 'Biofuel Production Technologies', false), (171, 'Animation and Multimedia Design', false),
    (8014, 'Social Service (evening attendance)', true), (9003, 'Agronomy', false),
    (9070, 'Communication Design', false), (9085, 'Veterinary Nursing', false),
    (9119, 'Informatics Engineering', false), (9130, 'Equinculture', false),
    (9147, 'Management', false), (9238, 'Social Service', false), (9254, 'Tourism', false),
    (9500, 'Nursing', false), (9556, 'Oral Hygiene', false),
    (9670, 'Advertising and Marketing Management', false),
    (9773, 'Journalism and Communication', false), (9853, 'Basic Education', false),
    (9991, 'Management (evening attendance)', true);

CREATE TABLE application_modes (application_mode_id smallint PRIMARY KEY, name text NOT NULL UNIQUE);
INSERT INTO application_modes VALUES
    (1, '1st phase - general contingent'), (2, 'Ordinance No. 612/93'),
    (5, '1st phase - special contingent (Azores Island)'), (7, 'Holders of other higher courses'),
    (10, 'Ordinance No. 854-B/99'), (15, 'International student (bachelor)'),
    (16, '1st phase - special contingent (Madeira Island)'), (17, '2nd phase - general contingent'),
    (18, '3rd phase - general contingent'), (26, 'Ordinance No. 533-A/99, item b2 (Different Plan)'),
    (27, 'Ordinance No. 533-A/99, item b3 (Other Institution)'), (39, 'Over 23 years old'),
    (42, 'Transfer'), (43, 'Change of course'), (44, 'Technological specialization diploma holders'),
    (51, 'Change of institution/course'), (53, 'Short cycle diploma holders'),
    (57, 'Change of institution/course (International)');

CREATE TABLE qualifications (qualification_id smallint PRIMARY KEY, name text NOT NULL UNIQUE);
INSERT INTO qualifications VALUES
    (1, 'Secondary education (12th year)'), (2, 'Higher education - bachelor''s degree'),
    (3, 'Higher education - degree'), (4, 'Higher education - master''s'),
    (5, 'Higher education - doctorate'), (6, 'Frequency of higher education'),
    (9, '12th year - not completed'), (10, '11th year - not completed'), (11, '7th year (old)'),
    (12, 'Other - 11th year'), (13, '2nd year complementary high school course'),
    (14, '10th year'), (15, '10th year - not completed'), (18, 'General commerce course'),
    (19, 'Basic education 3rd cycle'), (20, 'Complementary high school course'),
    (22, 'Technical-professional course'), (25, 'Complementary high school course - not concluded'),
    (26, '7th year'), (27, '2nd cycle of the general high school course'),
    (29, '9th year - not completed'), (30, '8th year'),
    (31, 'General course of administration and commerce'),
    (33, 'Supplementary accounting and administration'), (34, 'Unknown'),
    (35, 'Cannot read or write'), (36, 'Can read without a 4th year'),
    (37, 'Basic education 1st cycle'), (38, 'Basic education 2nd cycle'),
    (39, 'Technological specialization course'), (40, 'Higher education - degree (1st cycle)'),
    (41, 'Specialized higher studies course'), (42, 'Professional higher technical course'),
    (43, 'Higher education - master (2nd cycle)'), (44, 'Higher education - doctorate (3rd cycle)');

CREATE TABLE occupations (occupation_id smallint PRIMARY KEY, name text NOT NULL UNIQUE);
INSERT INTO occupations VALUES
    (0, 'Student'), (1, 'Legislators, directors and executive managers'),
    (2, 'Specialists in intellectual and scientific activities'),
    (3, 'Intermediate level technicians and professions'), (4, 'Administrative staff'),
    (5, 'Personal services, security and sellers'), (6, 'Farmers and skilled agricultural workers'),
    (7, 'Skilled workers in industry and construction'), (8, 'Machine operators and assembly workers'),
    (9, 'Unskilled workers'), (10, 'Armed forces professions'), (90, 'Other situation'),
    (99, 'Unknown'), (101, 'Armed forces officers'), (102, 'Armed forces sergeants'),
    (103, 'Other armed forces personnel'), (112, 'Directors of administrative and commercial services'),
    (114, 'Hotel, catering and trade directors'), (121, 'Specialists in physical sciences and engineering'),
    (122, 'Health professionals'), (123, 'Teachers'), (124, 'Specialists in finance and administration'),
    (125, 'ICT specialists'), (131, 'Science and engineering technicians'),
    (132, 'Intermediate level health professionals'), (134, 'Legal, social and cultural technicians'),
    (135, 'ICT technicians'), (141, 'Office workers and secretaries'),
    (143, 'Accounting, statistical and financial operators'), (144, 'Other administrative support staff'),
    (151, 'Personal service workers'), (152, 'Sellers'), (153, 'Personal care workers'),
    (154, 'Protection and security services'), (161, 'Market-oriented farmers'),
    (163, 'Subsistence farmers, fishermen and hunters'), (171, 'Skilled construction workers'),
    (172, 'Skilled metal workers'), (173, 'Printing, precision and craft workers'),
    (174, 'Skilled electricity and electronics workers'),
    (175, 'Food, wood and clothing industry workers'), (181, 'Fixed plant and machine operators'),
    (182, 'Assembly workers'), (183, 'Vehicle drivers'), (191, 'Cleaning workers'),
    (192, 'Unskilled agricultural workers'), (193, 'Unskilled industry and transport workers'),
    (194, 'Meal preparation assistants'), (195, 'Street vendors');

-- economy of the enrolment year (3NF)
CREATE TABLE economic_periods (
    economic_period_id smallint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    unemployment_rate  numeric(4, 1) NOT NULL,
    inflation_rate     numeric(4, 1) NOT NULL,
    gdp                numeric(5, 2) NOT NULL,
    UNIQUE (unemployment_rate, inflation_rate, gdp)
);

-- students
CREATE TABLE students (
    student_id              integer GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    gender                  text     NOT NULL CHECK (gender IN ('Female', 'Male')),
    age_at_enrollment       smallint NOT NULL CHECK (age_at_enrollment BETWEEN 15 AND 99),
    marital_status_id       smallint NOT NULL REFERENCES marital_statuses,
    nationality_id          smallint NOT NULL REFERENCES nationalities,
    displaced               boolean  NOT NULL,
    special_needs           boolean  NOT NULL,
    mother_qualification_id smallint NOT NULL REFERENCES qualifications,
    father_qualification_id smallint NOT NULL REFERENCES qualifications,
    mother_occupation_id    smallint NOT NULL REFERENCES occupations,
    father_occupation_id    smallint NOT NULL REFERENCES occupations
);

CREATE TABLE enrollments (
    student_id                   integer PRIMARY KEY REFERENCES students ON DELETE CASCADE,
    course_id                    smallint NOT NULL REFERENCES courses,
    application_mode_id          smallint NOT NULL REFERENCES application_modes,
    application_order            smallint NOT NULL CHECK (application_order BETWEEN 0 AND 9),
    previous_qualification_id    smallint NOT NULL REFERENCES qualifications,
    previous_qualification_grade numeric(4, 1) NOT NULL CHECK (previous_qualification_grade BETWEEN 0 AND 200),
    admission_grade              numeric(4, 1) NOT NULL CHECK (admission_grade BETWEEN 0 AND 200),
    economic_period_id           smallint REFERENCES economic_periods,
    scholarship_holder           boolean NOT NULL,
    debtor                       boolean NOT NULL,
    tuition_fees_up_to_date      boolean NOT NULL,
    status text NOT NULL DEFAULT 'enrolled' CHECK (status IN ('enrolled', 'dropout', 'graduate'))
);
CREATE INDEX enrollments_course_scholarship_idx ON enrollments (course_id, scholarship_holder);

-- one row per student and semester
CREATE TABLE semester_results (
    student_id                integer  NOT NULL REFERENCES students ON DELETE CASCADE,
    semester                  smallint NOT NULL CHECK (semester IN (1, 2)),
    units_credited            smallint NOT NULL CHECK (units_credited >= 0),
    units_enrolled            smallint NOT NULL CHECK (units_enrolled >= 0),
    evaluations               smallint NOT NULL CHECK (evaluations >= 0),
    units_approved            smallint NOT NULL CHECK (units_approved >= 0),
    units_without_evaluations smallint NOT NULL CHECK (units_without_evaluations >= 0),
    grade_average             numeric(6, 4) CHECK (grade_average BETWEEN 0 AND 20),
    PRIMARY KEY (student_id, semester),
    CONSTRAINT units_fit CHECK (units_approved <= units_enrolled AND units_credited <= units_enrolled
                                AND units_approved <= evaluations),
    CONSTRAINT grade_only_with_passed_units CHECK ((grade_average IS NULL) = (units_approved = 0))
);

-- model input
CREATE VIEW student_features AS
SELECT st.student_id,
       st.gender, st.age_at_enrollment, ms.name AS marital_status,
       n.name AS nationality, n.name <> 'Portuguese' AS international,
       st.displaced, st.special_needs,
       mq.name AS mother_qualification, fq.name AS father_qualification,
       mo.name AS mother_occupation, fo.name AS father_occupation,
       c.name AS course, c.evening AS evening_attendance,
       am.name AS application_mode, e.application_order,
       pq.name AS previous_qualification,
       e.previous_qualification_grade::float8 AS previous_qualification_grade,
       e.admission_grade::float8 AS admission_grade,
       e.scholarship_holder, e.debtor, e.tuition_fees_up_to_date,
       ep.unemployment_rate::float8 AS unemployment_rate,
       ep.inflation_rate::float8    AS inflation_rate,
       ep.gdp::float8               AS gdp,
       s1.units_credited AS sem1_credited, s1.units_enrolled AS sem1_enrolled,
       s1.evaluations AS sem1_evaluations, s1.units_approved AS sem1_approved,
       s1.units_without_evaluations AS sem1_without_evaluations,
       s1.grade_average::float8 AS sem1_grade,
       s2.units_credited AS sem2_credited, s2.units_enrolled AS sem2_enrolled,
       s2.evaluations AS sem2_evaluations, s2.units_approved AS sem2_approved,
       s2.units_without_evaluations AS sem2_without_evaluations,
       s2.grade_average::float8 AS sem2_grade,
       e.status,
       CASE e.status WHEN 'dropout' THEN true WHEN 'graduate' THEN false END AS dropped_out
FROM students st
JOIN enrollments e        USING (student_id)
JOIN courses c            USING (course_id)
JOIN application_modes am USING (application_mode_id)
JOIN marital_statuses ms  USING (marital_status_id)
JOIN nationalities n      USING (nationality_id)
JOIN qualifications pq ON pq.qualification_id = e.previous_qualification_id
JOIN qualifications mq ON mq.qualification_id = st.mother_qualification_id
JOIN qualifications fq ON fq.qualification_id = st.father_qualification_id
JOIN occupations mo    ON mo.occupation_id = st.mother_occupation_id
JOIN occupations fo    ON fo.occupation_id = st.father_occupation_id
LEFT JOIN economic_periods ep USING (economic_period_id)
JOIN semester_results s1 ON s1.student_id = st.student_id AND s1.semester = 1
JOIN semester_results s2 ON s2.student_id = st.student_id AND s2.semester = 2;

-- JSONB and flat copies for the benchmark
CREATE TABLE student_documents (
    student_id integer PRIMARY KEY REFERENCES students ON DELETE CASCADE,
    doc        jsonb NOT NULL
);
CREATE INDEX student_documents_doc_idx ON student_documents USING gin (doc jsonb_path_ops);

CREATE MATERIALIZED VIEW student_flat AS SELECT * FROM student_features WITH NO DATA;
CREATE INDEX student_flat_course_scholarship_idx ON student_flat (course, scholarship_holder);

CREATE VIEW structure_sizes AS
SELECT 'normalised' AS structure,
       (SELECT sum(pg_total_relation_size(t))
        FROM unnest(ARRAY['students', 'enrollments', 'semester_results', 'courses',
                          'application_modes', 'marital_statuses', 'nationalities',
                          'qualifications', 'occupations', 'economic_periods']::regclass[]) t)::bigint AS bytes
UNION ALL SELECT 'flat',  pg_total_relation_size('student_flat')
UNION ALL SELECT 'jsonb', pg_total_relation_size('student_documents');

-- model output
CREATE TABLE model_runs (
    run_id        integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    algorithm     text NOT NULL,
    params        jsonb NOT NULL,
    trained_at    timestamptz NOT NULL DEFAULT now(),
    train_rows    integer NOT NULL,
    test_rows     integer NOT NULL,
    threshold     double precision NOT NULL,
    cv_roc_auc    double precision NOT NULL,
    accuracy      double precision NOT NULL,
    precision_    double precision NOT NULL,
    recall        double precision NOT NULL,
    f1            double precision NOT NULL,
    roc_auc       double precision NOT NULL,
    true_neg      integer NOT NULL,
    false_pos     integer NOT NULL,
    false_neg     integer NOT NULL,
    true_pos      integer NOT NULL,
    artifact      text,
    is_active     boolean NOT NULL DEFAULT false
);
-- only one active model
CREATE UNIQUE INDEX model_runs_one_active_idx ON model_runs (is_active) WHERE is_active;

CREATE TABLE predictions (
    run_id              integer NOT NULL REFERENCES model_runs ON DELETE CASCADE,
    student_id          integer NOT NULL REFERENCES students ON DELETE CASCADE,
    dropout_probability double precision NOT NULL CHECK (dropout_probability BETWEEN 0 AND 1),
    predicted_dropout   boolean NOT NULL,
    risk_level          text GENERATED ALWAYS AS (
        CASE WHEN NOT predicted_dropout       THEN 'low'
             WHEN dropout_probability >= 0.7  THEN 'high'
             ELSE 'medium' END) STORED,
    source              text NOT NULL CHECK (source IN ('cross_validation', 'test', 'live')),
    predicted_at        timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, student_id)
);
CREATE INDEX predictions_run_probability_idx ON predictions (run_id, dropout_probability DESC);

CREATE TABLE feature_importance (
    run_id     integer NOT NULL REFERENCES model_runs ON DELETE CASCADE,
    feature    text NOT NULL,
    importance double precision NOT NULL,
    PRIMARY KEY (run_id, feature)
);

CREATE TABLE benchmark_results (
    benchmark_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    measured_at  timestamptz NOT NULL DEFAULT now(),
    task         text NOT NULL,
    structure    text NOT NULL CHECK (structure IN ('normalised', 'flat', 'jsonb')),
    repeats      integer NOT NULL,
    median_ms    double precision NOT NULL,
    p95_ms       double precision NOT NULL
);
