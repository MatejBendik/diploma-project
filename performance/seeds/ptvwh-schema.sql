-- ==============================================================================
-- AIS TUKE - Kompletná databázová schéma s fakultami a ročníkmi
-- ==============================================================================

-- Nastavenie encoding na UTF-8
SET CLIENT_ENCODING TO 'UTF8';

-- Drop existing tables (v správnom poradí - najprv závislé tabuľky)
DROP TABLE IF EXISTS exam_registrations CASCADE;
DROP TABLE IF EXISTS grades CASCADE;
DROP TABLE IF EXISTS exams CASCADE;
DROP TABLE IF EXISTS user_schedules CASCADE;
DROP TABLE IF EXISTS course_schedules CASCADE;
DROP TABLE IF EXISTS enrollments CASCADE;
DROP TABLE IF EXISTS courses CASCADE;
DROP TABLE IF EXISTS teachers CASCADE;
DROP TABLE IF EXISTS users CASCADE;
DROP TABLE IF EXISTS faculties CASCADE;

-- ==============================================================================
-- VYTVORENIE TABULIEK
-- ==============================================================================

-- 1. FACULTIES (Fakulty)
CREATE TABLE faculties (
    id SERIAL PRIMARY KEY,
    code VARCHAR(10) UNIQUE NOT NULL,
    name VARCHAR(255) NOT NULL,
    full_name TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. USERS (Používatelia - študenti, učitelia, admin)
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    role VARCHAR(50) DEFAULT 'student',
    faculty_id INTEGER REFERENCES faculties(id) ON DELETE SET NULL,
    study_year INTEGER DEFAULT 1,
    academic_year VARCHAR(20) DEFAULT '2024/2025',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3. TEACHERS (Učitelia)
CREATE TABLE teachers (
    id SERIAL PRIMARY KEY,
    full_name VARCHAR(255) NOT NULL,
    email VARCHAR(255),
    department VARCHAR(255),
    faculty_id INTEGER REFERENCES faculties(id) ON DELETE SET NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 4. COURSES (Predmety)
CREATE TABLE courses (
    id SERIAL PRIMARY KEY,
    code VARCHAR(50) UNIQUE NOT NULL,
    name VARCHAR(255) NOT NULL,
    credits INTEGER NOT NULL DEFAULT 0,
    semester VARCHAR(50),
    teacher_id INTEGER REFERENCES teachers(id) ON DELETE SET NULL,
    faculty_id INTEGER REFERENCES faculties(id) ON DELETE SET NULL,
    study_year INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 5. ENROLLMENTS (Zápisy predmetov)
CREATE TABLE enrollments (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    course_id INTEGER REFERENCES courses(id) ON DELETE CASCADE,
    academic_year VARCHAR(20) DEFAULT '2024/2025',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, course_id)
);

-- 6. EXAMS (Skúšky)
CREATE TABLE exams (
    id SERIAL PRIMARY KEY,
    course_id INTEGER REFERENCES courses(id) ON DELETE CASCADE,
    exam_date DATE NOT NULL,
    exam_time TIME NOT NULL,
    room VARCHAR(50),
    capacity INTEGER DEFAULT 30,
    registered_count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 7. EXAM_REGISTRATIONS (Prihlášky na skúšky)
CREATE TABLE exam_registrations (
    id SERIAL PRIMARY KEY,
    exam_id INTEGER REFERENCES exams(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(exam_id, user_id)
);

-- 8. GRADES (Známky) - ZJEDNODUŠENÁ SCHÉMA (bez grade_numeric)
DROP TABLE IF EXISTS grades CASCADE;

CREATE TABLE grades (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    course_id INTEGER REFERENCES courses(id) ON DELETE CASCADE,
    percentage DECIMAL(5,2) NOT NULL, -- Percentá 0-100%
    grade VARCHAR(5) NOT NULL, -- A, B, C, D, E, FX
    credits_earned INTEGER DEFAULT 0, -- Získané kredity (0 ak FX)
    grade_date DATE,
    academic_year VARCHAR(20) DEFAULT '2024/2025',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, course_id, academic_year)
);

-- 9. COURSE_SCHEDULES (Rozvrh predmetov - časové sloty)
CREATE TABLE course_schedules (
    id SERIAL PRIMARY KEY,
    course_id INTEGER REFERENCES courses(id) ON DELETE CASCADE,
    schedule_type VARCHAR(50) NOT NULL, -- 'lecture' (prednáška) alebo 'exercise' (cvičenie)
    day_of_week INTEGER NOT NULL, -- 1=Pondelok, 2=Utorok, ..., 5=Piatok
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    room VARCHAR(50),
    teacher_id INTEGER REFERENCES users(id),
    max_students INTEGER DEFAULT 30, -- Kapacita pre cvičenia
    current_students INTEGER DEFAULT 0, -- Aktuálny počet zapísaných študentov
    semester VARCHAR(20) DEFAULT 'zimný', -- 'zimný' alebo 'letný'
    academic_year VARCHAR(20) DEFAULT '2024/2025',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(course_id, schedule_type, day_of_week, start_time, academic_year)
);

-- 10. USER_SCHEDULES (Osobné rozvrhy študentov)
CREATE TABLE user_schedules (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    course_schedule_id INTEGER REFERENCES course_schedules(id) ON DELETE CASCADE,
    enrollment_id INTEGER REFERENCES enrollments(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, course_schedule_id)
);

-- Index pre rýchlejšie vyhľadávanie
CREATE INDEX idx_course_schedules_course ON course_schedules(course_id);
CREATE INDEX idx_user_schedules_user ON user_schedules(user_id);

-- ==============================================================================
-- NAPLNENIE DÁTAMI
-- ==============================================================================

-- 1. FAKULTY
INSERT INTO faculties (code, name, full_name) VALUES
('EKF', 'Ekonomická fakulta', 'Ekonomická fakulta'),
('FBERG', 'FBERG', 'Fakulta baníctva, ekológie, riadenia a geotechnológií'),
('FMMR', 'FMMR', 'Fakulta materiálov, metalurgie a recyklácie');

-- 2. ŠTUDENTI (heslo pre všetkých: heslo123)
INSERT INTO users (username, password_hash, full_name, role, faculty_id, study_year, academic_year) VALUES
('student@tuke.sk', 'dummy_hash', 'Ján Novák', 'student', 1, 1, '2024/2025'),
('student2@tuke.sk', 'dummy_hash', 'Mária Kováčová', 'student', 2, 2, '2024/2025'),
('student3@tuke.sk', 'dummy_hash', 'Peter Horák', 'student', 3, 3, '2024/2025');

-- 3. UČITELIA
INSERT INTO teachers (full_name, email, department, faculty_id) VALUES
('Doc. ing. Peter Horák', 'peter.horak@tuke.sk', 'Katedra financií', 1),
('Ing. Mária Kováčová', 'maria.kovacova@tuke.sk', 'Katedra účtovníctva', 1),
('Prof. Ing. Ján Novotný', 'jan.novotny@tuke.sk', 'Katedra baníctva', 2),
('Dr. Eva Novotná', 'eva.novotna@tuke.sk', 'Katedra metalurgie', 3);

-- 4. PREDMETY - EKF 1. ročník
INSERT INTO courses (code, name, credits, semester, teacher_id, faculty_id, study_year) VALUES
('35000348', 'Accounting I.', 4, 'zimný', 1, 1, 1),
('2401501', 'Dejiny ekonomických teórií', 3, 'zimný', 1, 1, 1),
('2405433', 'Dejiny peňazí', 3, 'zimný', 2, 1, 1),
('35000465', 'Basics of Law for Economists', 3, 'letný', 2, 1, 1),
('35000344', 'Business and Enterpreneurship', 5, 'letný', 1, 1, 1),
('35000377', 'Accounting', 4, 'zimný', 2, 1, 1);

-- PREDMETY - EKF 2. ročník
INSERT INTO courses (code, name, credits, semester, teacher_id, faculty_id, study_year) VALUES
('35000410', 'Accounting II', 4, 'zimný', 1, 1, 2),
('35000372', 'Accounting of the Financial Institutions', 5, 'zimný', 1, 1, 2),
('35000416', 'Accounting of the Public Sector', 4, 'letný', 2, 1, 2),
('2401821', 'Bankovníctvo', 4, 'letný', 1, 1, 2),
('35000349', 'Banking', 4, 'zimný', 2, 1, 2);

-- PREDMETY - FBERG 1. ročník
INSERT INTO courses (code, name, credits, semester, teacher_id, faculty_id, study_year) VALUES
('21000758', 'Algoritmizácia a programovanie', 5, 'zimný', 3, 2, 1),
('2110991', 'Algoritmizácia a programovanie', 6, 'zimný', 3, 2, 1),
('2129971', 'Angličtina v baníctve a tunelárstve', 4, 'letný', 3, 2, 1);

-- PREDMETY - FMMR 1. ročník
INSERT INTO courses (code, name, credits, semester, teacher_id, faculty_id, study_year) VALUES
('22000900', 'Algoritmizácia a programovanie', 5, 'zimný', 4, 3, 1),
('2201341', 'Analytická chémia', 5, 'zimný', 4, 3, 1),
('22000515', 'Analytická chémia', 5, 'letný', 4, 3, 1);

-- 5. ENROLLMENTS (Študent ID=1 má zapísané predmety z EKF 1. ročníka)
INSERT INTO enrollments (user_id, course_id, academic_year)
SELECT 1, id, '2024/2025'
FROM courses
WHERE faculty_id = 1 AND study_year = 1;

-- 6. EXAMS (Skúšky pre predmety EKF 1. ročník)
INSERT INTO exams (course_id, exam_date, exam_time, room, capacity, registered_count)
SELECT 
  id,
  CURRENT_DATE + (ROW_NUMBER() OVER (ORDER BY id) * INTERVAL '3 days'),
  '09:00:00'::time + (ROW_NUMBER() OVER (ORDER BY id) * INTERVAL '1 hour'),
  'A' || (100 + ROW_NUMBER() OVER (ORDER BY id)),
  40,
  (ROW_NUMBER() OVER (ORDER BY id) * 5)
FROM courses
WHERE faculty_id = 1 AND study_year = 1;

-- 7. EXAM_REGISTRATIONS (Študent je prihlásený na 1. skúšku)
INSERT INTO exam_registrations (exam_id, user_id)
SELECT id, 1
FROM exams
ORDER BY id
LIMIT 1;

-- 8. GRADES (Testovací študent má nejaké známky) - BEZ grade_numeric
INSERT INTO grades (user_id, course_id, percentage, grade, credits_earned, grade_date, academic_year)
VALUES
(1, (SELECT id FROM courses WHERE code = '2401501'), 85.50, 'A', 3, '2024-06-15', '2024/2025'),
(1, (SELECT id FROM courses WHERE code = '2405433'), 72.00, 'C', 3, '2024-06-20', '2024/2025'),
(1, (SELECT id FROM courses WHERE code = '35000348'), 45.00, 'FX', 0, '2024-06-25', '2024/2025');

-- 9. COURSE_SCHEDULES (Rozvrh hodín pre EKF 1. ročník)
-- Accounting I. (35000348)
INSERT INTO course_schedules (course_id, schedule_type, day_of_week, start_time, end_time, room, teacher_id, max_students, semester)
VALUES
((SELECT id FROM courses WHERE code = '35000348'), 'lecture', 1, '09:00', '10:30', 'A301', 1, 200, 'zimný'),
((SELECT id FROM courses WHERE code = '35000348'), 'exercise', 2, '11:00', '12:30', 'B201', 2, 30, 'zimný'),
((SELECT id FROM courses WHERE code = '35000348'), 'exercise', 3, '13:00', '14:30', 'B202', 2, 30, 'zimný');

-- Dejiny ekonomických teórií (2401501)
INSERT INTO course_schedules (course_id, schedule_type, day_of_week, start_time, end_time, room, teacher_id, max_students, semester)
VALUES
((SELECT id FROM courses WHERE code = '2401501'), 'lecture', 2, '09:00', '10:30', 'A302', 1, 150, 'zimný'),
((SELECT id FROM courses WHERE code = '2401501'), 'exercise', 4, '11:00', '12:30', 'B203', 2, 25, 'zimný'),
((SELECT id FROM courses WHERE code = '2401501'), 'exercise', 5, '09:00', '10:30', 'B203', 2, 25, 'zimný');

-- Dejiny peňazí (2405433)
INSERT INTO course_schedules (course_id, schedule_type, day_of_week, start_time, end_time, room, teacher_id, max_students, semester)
VALUES
((SELECT id FROM courses WHERE code = '2405433'), 'lecture', 3, '09:00', '10:30', 'A303', 2, 150, 'zimný'),
((SELECT id FROM courses WHERE code = '2405433'), 'exercise', 5, '11:00', '12:30', 'B204', 2, 25, 'zimný'),
((SELECT id FROM courses WHERE code = '2405433'), 'exercise', 1, '13:00', '14:30', 'B204', 2, 25, 'zimný');

-- Basics of Law for Economists (35000465)
INSERT INTO course_schedules (course_id, schedule_type, day_of_week, start_time, end_time, room, teacher_id, max_students, semester)
VALUES
((SELECT id FROM courses WHERE code = '35000465'), 'lecture', 4, '09:00', '10:30', 'A304', 2, 150, 'letný'),
((SELECT id FROM courses WHERE code = '35000465'), 'exercise', 1, '13:00', '14:30', 'B205', 2, 25, 'letný');

-- Business and Enterpreneurship (35000344)
INSERT INTO course_schedules (course_id, schedule_type, day_of_week, start_time, end_time, room, teacher_id, max_students, semester)
VALUES
((SELECT id FROM courses WHERE code = '35000344'), 'lecture', 5, '09:00', '10:30', 'A305', 1, 150, 'letný'),
((SELECT id FROM courses WHERE code = '35000344'), 'exercise', 2, '13:00', '14:30', 'B206', 1, 25, 'letný');

-- Accounting (35000377)
INSERT INTO course_schedules (course_id, schedule_type, day_of_week, start_time, end_time, room, teacher_id, max_students, semester)
VALUES
((SELECT id FROM courses WHERE code = '35000377'), 'lecture', 1, '11:00', '12:30', 'A306', 2, 150, 'zimný'),
((SELECT id FROM courses WHERE code = '35000377'), 'exercise', 3, '15:00', '16:30', 'B207', 2, 25, 'zimný'),
((SELECT id FROM courses WHERE code = '35000377'), 'exercise', 4, '15:00', '16:30', 'B207', 2, 25, 'zimný');

-- ==============================================================================
-- OVERENIE VYTVORENIA
-- ==============================================================================

-- Počet záznamov v každej tabuľke
SELECT 
  'faculties' as table_name, COUNT(*) as count FROM faculties
UNION ALL
SELECT 'users', COUNT(*) FROM users
UNION ALL
SELECT 'teachers', COUNT(*) FROM teachers
UNION ALL
SELECT 'courses', COUNT(*) FROM courses
UNION ALL
SELECT 'enrollments', COUNT(*) FROM enrollments
UNION ALL
SELECT 'exams', COUNT(*) FROM exams
UNION ALL
SELECT 'exam_registrations', COUNT(*) FROM exam_registrations
UNION ALL
SELECT 'grades', COUNT(*) FROM grades
UNION ALL
SELECT 'course_schedules', COUNT(*) FROM course_schedules
UNION ALL
SELECT 'user_schedules', COUNT(*) FROM user_schedules;

-- Kontrola študenta a jeho zapísaných predmetov
SELECT 
  u.full_name as student,
  f.code as faculty,
  u.study_year,
  COUNT(e.id) as enrolled_courses
FROM users u
LEFT JOIN faculties f ON u.faculty_id = f.id
LEFT JOIN enrollments e ON u.id = e.user_id
WHERE u.role = 'student'
GROUP BY u.id, u.full_name, f.code, u.study_year;

-- Kontrola predmetov po fakultách
SELECT 
  f.code as faculty,
  c.study_year,
  COUNT(c.id) as courses_count
FROM faculties f
LEFT JOIN courses c ON f.id = c.faculty_id
GROUP BY f.code, c.study_year
ORDER BY f.code, c.study_year;

-- ==============================================================================
-- KONIEC SCRIPTU
-- ==============================================================================

-- Zobraz správu o úspešnom vytvorení
SELECT '✅ Databáza bola úspešne vytvorená a naplnená dátami!' as message;
