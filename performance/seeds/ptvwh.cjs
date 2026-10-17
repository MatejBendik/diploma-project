const {Pool}=require('/app/node_modules/pg');const fs=require('fs');
const db=new Pool({host:process.env.DB_HOST,port:5432,user:process.env.DB_USER,password:process.env.DB_PASSWORD,database:process.env.DB_NAME});
(async()=>{
 await db.query(fs.readFileSync('/experiment-seeds/ptvwh-schema.sql','utf8'));
 await db.query(fs.readFileSync('/experiment-seeds/ptvwh-programs.sql','utf8'));
 await db.query('TRUNCATE users, courses CASCADE');
 const faculty=(await db.query('SELECT id FROM faculties ORDER BY id LIMIT 1')).rows[0].id;
 for(let i=1;i<=10;i++)await db.query('INSERT INTO users(username,password_hash,full_name,role,faculty_id,study_year) VALUES($1,$2,$3,$4,$5,1)',[`psi_student${i}`,'PSI-test-2026',`PSI Student ${i}`,'student',faculty]);
 for(let i=1;i<=50;i++)await db.query('INSERT INTO courses(code,name,credits,semester,faculty_id,study_year) VALUES($1,$2,5,$3,$4,1)',[`PSI${i}`,`PSI Course ${i}`,'Winter 2026',faculty]);
 await db.end();
})().catch(async()=>{await db.end();process.exit(1)});
