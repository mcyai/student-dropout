from dataclasses import dataclass

import psycopg


@dataclass
class Semester:
    enrolled: int
    evaluations: int
    approved: int
    grade: float | None = None  # 0-20
    credited: int = 0
    without_evaluations: int = 0

    def check(self, name: str) -> None:
        if self.approved > self.enrolled or self.credited > self.enrolled:
            raise ValueError(f"{name}: more units passed or credited than enrolled.")
        if self.approved > self.evaluations:
            raise ValueError(f"{name}: more units passed than exams taken.")
        if (self.grade is None) != (self.approved == 0):
            raise ValueError(f"{name}: an average grade exists only when a unit was passed.")
        if self.grade is not None and not 0 <= self.grade <= 20:
            raise ValueError(f"{name}: the average grade must be between 0 and 20.")


@dataclass
class NewStudent:
    course: str
    gender: str
    age_at_enrollment: int
    admission_grade: float
    previous_qualification_grade: float
    scholarship_holder: bool
    debtor: bool
    tuition_fees_up_to_date: bool
    first: Semester
    second: Semester
    displaced: bool = False
    special_needs: bool = False
    # defaults for fields not in the form
    marital_status: str = "Single"
    nationality: str = "Portuguese"
    application_mode: str = "1st phase - general contingent"
    application_order: int = 1
    previous_qualification: str = "Secondary education (12th year)"
    mother_qualification: str = "Unknown"
    father_qualification: str = "Unknown"
    mother_occupation: str = "Unknown"
    father_occupation: str = "Unknown"

    def check(self) -> None:
        self.first.check("1st semester")
        self.second.check("2nd semester")


def add_student(conn: psycopg.Connection, s: NewStudent) -> int:
    s.check()
    with conn.transaction():
        student_id = conn.execute(
            """INSERT INTO students (gender, age_at_enrollment, marital_status_id, nationality_id,
                   displaced, special_needs, mother_qualification_id, father_qualification_id,
                   mother_occupation_id, father_occupation_id)
               VALUES (%s, %s,
                   (SELECT marital_status_id FROM marital_statuses WHERE name = %s),
                   (SELECT nationality_id FROM nationalities WHERE name = %s), %s, %s,
                   (SELECT qualification_id FROM qualifications WHERE name = %s),
                   (SELECT qualification_id FROM qualifications WHERE name = %s),
                   (SELECT occupation_id FROM occupations WHERE name = %s),
                   (SELECT occupation_id FROM occupations WHERE name = %s))
               RETURNING student_id""",
            (s.gender, s.age_at_enrollment, s.marital_status, s.nationality, s.displaced,
             s.special_needs, s.mother_qualification, s.father_qualification,
             s.mother_occupation, s.father_occupation),
        ).fetchone()[0]
        conn.execute(
            """INSERT INTO enrollments (student_id, course_id, application_mode_id,
                   application_order, previous_qualification_id, previous_qualification_grade,
                   admission_grade, scholarship_holder, debtor, tuition_fees_up_to_date)
               VALUES (%s, (SELECT course_id FROM courses WHERE name = %s),
                   (SELECT application_mode_id FROM application_modes WHERE name = %s), %s,
                   (SELECT qualification_id FROM qualifications WHERE name = %s), %s, %s,
                   %s, %s, %s)""",
            (student_id, s.course, s.application_mode, s.application_order,
             s.previous_qualification, s.previous_qualification_grade, s.admission_grade,
             s.scholarship_holder, s.debtor, s.tuition_fees_up_to_date),
        )
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO semester_results (student_id, semester, units_credited,
                       units_enrolled, evaluations, units_approved, units_without_evaluations,
                       grade_average) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                [(student_id, n, t.credited, t.enrolled, t.evaluations, t.approved,
                  t.without_evaluations, t.grade) for n, t in ((1, s.first), (2, s.second))])
    return student_id
