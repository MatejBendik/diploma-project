-- Drop existing tables if they exist
DROP TABLE IF EXISTS grades CASCADE;
DROP TABLE IF EXISTS enrollments CASCADE;
DROP TABLE IF EXISTS exams CASCADE;
DROP TABLE IF EXISTS courses CASCADE;
DROP TABLE IF EXISTS users CASCADE;
DROP TABLE IF EXISTS study_programs CASCADE;
DROP TABLE IF EXISTS rooms CASCADE;

-- Create study_programs table
CREATE TABLE study_programs (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    code VARCHAR(50) NOT NULL UNIQUE,
    degree_level VARCHAR(50) NOT NULL, -- Bachelor, Master, PhD
    duration_years INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create users table
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('student', 'teacher', 'admin')),
    student_id VARCHAR(50) UNIQUE,
    study_program_id INTEGER REFERENCES study_programs(id),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create index on email for faster lookups
CREATE INDEX idx_users_email ON users(email);
CREATE INDEX idx_users_role ON users(role);

-- Create rooms table
CREATE TABLE rooms (
    id SERIAL PRIMARY KEY,
    code VARCHAR(50) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    capacity INTEGER,
    building VARCHAR(100),
    -- Whether this room/cabinet can be used for scheduling/exams
    is_available BOOLEAN DEFAULT TRUE,
    -- Optional availability window (if null, treated as always available)
    available_from TIMESTAMP,
    available_to TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create courses table
CREATE TABLE courses (
    id SERIAL PRIMARY KEY,
    code VARCHAR(50) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    credits INTEGER NOT NULL,
    semester VARCHAR(50) NOT NULL, -- e.g., "Winter 2024/2025", "Summer 2025"
    description TEXT,
    teacher_id INTEGER REFERENCES users(id),
    study_program_id INTEGER REFERENCES study_programs(id),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create index on course code
CREATE INDEX idx_courses_code ON courses(code);
CREATE INDEX idx_courses_teacher ON courses(teacher_id);

-- Create enrollments table
CREATE TABLE enrollments (
    id SERIAL PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    enrolled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    status VARCHAR(20) DEFAULT 'active' CHECK (status IN ('active', 'dropped', 'completed')),
    UNIQUE(student_id, course_id)
);

-- Create indexes for faster queries
CREATE INDEX idx_enrollments_student ON enrollments(student_id);
CREATE INDEX idx_enrollments_course ON enrollments(course_id);

-- Create exams table
CREATE TABLE exams (
    id SERIAL PRIMARY KEY,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    exam_date TIMESTAMP NOT NULL,
    room_id INTEGER REFERENCES rooms(id),
    max_students INTEGER,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create index on exam date
CREATE INDEX idx_exams_date ON exams(exam_date);
CREATE INDEX idx_exams_course ON exams(course_id);

-- Create grades table (updated: pass 40 / exam 60 system)
CREATE TABLE grades (
    id SERIAL PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    -- Points from the ongoing assessment (залік), max 60
    -- Points from the ongoing assessment (залік), max 40
    pass_grade INTEGER CHECK (pass_grade >= 0 AND pass_grade <= 40),
    -- Points from the exam, max 60
    exam_points INTEGER CHECK (exam_points >= 0 AND exam_points <= 60),
    -- Computed total (pass_grade + exam_points), max 100
    total_points INTEGER CHECK (total_points >= 0 AND total_points <= 100),
    -- Whether the student passed the course (business rule applied by backend)
    is_pass BOOLEAN,
    date DATE NOT NULL DEFAULT CURRENT_DATE,
    teacher_id INTEGER REFERENCES users(id),
    exam_id INTEGER REFERENCES exams(id),
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(student_id, course_id)
);

-- Create course_schedules table
CREATE TABLE course_schedules (
    id SERIAL PRIMARY KEY,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    day_of_week INTEGER NOT NULL CHECK (day_of_week BETWEEN 1 AND 7), -- 1=Monday, 7=Sunday
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    class_type VARCHAR(50) NOT NULL CHECK (class_type IN ('lecture', 'lab', 'seminar', 'practice')),
    room_id INTEGER REFERENCES rooms(id),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes
CREATE INDEX idx_course_schedules_course ON course_schedules(course_id);
CREATE INDEX idx_course_schedules_day ON course_schedules(day_of_week);

COMMENT ON TABLE course_schedules IS 'Stores weekly schedule for courses';

-- Create indexes for faster queries
CREATE INDEX idx_grades_student ON grades(student_id);
CREATE INDEX idx_grades_course ON grades(course_id);
CREATE INDEX idx_grades_date ON grades(date);

-- Create function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Create triggers for updated_at
CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_courses_updated_at BEFORE UPDATE ON courses
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_grades_updated_at BEFORE UPDATE ON grades
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Add comments for documentation
COMMENT ON TABLE users IS 'Stores all system users including students, teachers, and administrators';
COMMENT ON TABLE courses IS 'Stores course information including code, credits, and assigned teacher';
COMMENT ON TABLE enrollments IS 'Links students to courses they are enrolled in';
COMMENT ON TABLE grades IS 'Stores final grades for students in courses';
COMMENT ON TABLE exams IS 'Stores exam schedules and details';
COMMENT ON TABLE rooms IS 'Stores classroom and examination room information';
COMMENT ON TABLE study_programs IS 'Stores degree programs offered by the university';

-- Create exam_registrations table
CREATE TABLE exam_registrations (
    id SERIAL PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(student_id, exam_id)
);

-- Create indexes
CREATE INDEX idx_exam_registrations_student ON exam_registrations(student_id);
CREATE INDEX idx_exam_registrations_exam ON exam_registrations(exam_id);COMMENT ON TABLE exam_registrations IS 'Stores student registrations for exams';