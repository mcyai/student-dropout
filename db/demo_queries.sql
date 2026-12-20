-- 1. raw CSV
SELECT * FROM staging.students_raw LIMIT 5;

-- 2. cleaned
SELECT * FROM student_features WHERE student_id = 2;

-- 3. semesters
SELECT * FROM semester_results WHERE student_id = 2;

-- 4. row counts
SELECT 'students' AS table_name, count(*) FROM students
UNION ALL SELECT 'enrollments', count(*) FROM enrollments
UNION ALL SELECT 'semester_results', count(*) FROM semester_results
UNION ALL SELECT 'economic_periods', count(*) FROM economic_periods
UNION ALL SELECT 'predictions', count(*) FROM predictions;

-- 5. should fail (units_fit)
UPDATE semester_results SET units_approved = 99
WHERE student_id = 2 AND semester = 1;

-- 6. riskiest students
SELECT p.student_id, c.name AS course, p.dropout_probability, p.risk_level
FROM predictions p
JOIN model_runs m USING (run_id)
JOIN enrollments e USING (student_id)
JOIN courses c USING (course_id)
WHERE m.is_active AND p.source = 'live'
ORDER BY p.dropout_probability DESC
LIMIT 10;

-- 7. model metrics
SELECT algorithm, accuracy, precision_ AS precision, recall, f1, roc_auc, is_active
FROM model_runs ORDER BY run_id DESC;
