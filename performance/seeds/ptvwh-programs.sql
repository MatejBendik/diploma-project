-- Vytvorenie tabuľky pre odbory
CREATE TABLE IF NOT EXISTS study_programs (
    id SERIAL PRIMARY KEY,
    code VARCHAR(50) UNIQUE NOT NULL,
    name VARCHAR(255) NOT NULL,
    faculty_id INTEGER REFERENCES faculties(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Pridanie study_program_id do users tabuľky
ALTER TABLE users 
ADD COLUMN IF NOT EXISTS study_program_id INTEGER REFERENCES study_programs(id);

-- Pridanie study_program_id do courses tabuľky
ALTER TABLE courses 
ADD COLUMN IF NOT EXISTS study_program_id INTEGER REFERENCES study_programs(id);

-- Vytvorenie indexov pre rýchlejšie vyhľadávanie
CREATE INDEX IF NOT EXISTS idx_users_study_program ON users(study_program_id);
CREATE INDEX IF NOT EXISTS idx_courses_study_program ON courses(study_program_id);

-- Vloženie odborov pre jednotlivé fakulty

-- EKF - Ekonomická fakulta
INSERT INTO study_programs (code, name, faculty_id) VALUES
('EKO', 'Ekonomika a manažment podniku', (SELECT id FROM faculties WHERE code = 'EKF')),
('FINUC', 'Financie, bankovníctvo a investovanie', (SELECT id FROM faculties WHERE code = 'EKF'))
ON CONFLICT (code) DO NOTHING;

-- FMMR - Fakulta materiálov, metalurgie a recyklácie
INSERT INTO study_programs (code, name, faculty_id) VALUES
('MATTECH', 'Materiálové inženýrstvo', (SELECT id FROM faculties WHERE code = 'FMMR')),
('RECYKL', 'Recyklácia a environmentálne technológie', (SELECT id FROM faculties WHERE code = 'FMMR'))
ON CONFLICT (code) DO NOTHING;

-- FBERG - Fakulta baníctva, ekológie, riadenia a geotechnológií
INSERT INTO study_programs (code, name, faculty_id) VALUES
('BANTECH', 'Baníctvo a geotechnológie', (SELECT id FROM faculties WHERE code = 'FBERG')),
('ENVIAZ', 'Environmentálne inženýrstvo', (SELECT id FROM faculties WHERE code = 'FBERG'))
ON CONFLICT (code) DO NOTHING;

-- SjF - Strojnícka fakulta
INSERT INTO study_programs (code, name, faculty_id) VALUES
('STROJ', 'Strojárstvo', (SELECT id FROM faculties WHERE code = 'SjF')),
('AUTOM', 'Automobilová výroba', (SELECT id FROM faculties WHERE code = 'SjF'))
ON CONFLICT (code) DO NOTHING;

-- FEI - Fakulta elektrotechniky a informatiky
INSERT INTO study_programs (code, name, faculty_id) VALUES
('INFORMB', 'Informatika', (SELECT id FROM faculties WHERE code = 'FEI')),
('ELEKT', 'Elektrotechnika', (SELECT id FROM faculties WHERE code = 'FEI'))
ON CONFLICT (code) DO NOTHING;

-- UVLF - Univerzitná veterinárna lekárska fakulta
INSERT INTO study_programs (code, name, faculty_id) VALUES
('VETMED', 'Všeobecné veterinárske lekárstvo', (SELECT id FROM faculties WHERE code = 'UVLF')),
('VETHYG', 'Veterinárna hygiena a bezpečnosť potravín', (SELECT id FROM faculties WHERE code = 'UVLF'))
ON CONFLICT (code) DO NOTHING;

-- FMMR - Fakulta materiálov, metalurgie a recyklácie (ak FMMR neexistuje, použijem alternatívny názov)
-- Ak je fakulta s iným kódom, doplň ju tu

COMMIT;
