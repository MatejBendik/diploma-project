const {Pool}=require('/app/node_modules/pg');
const bcrypt=require('/app/node_modules/bcrypt');
const fs=require('fs');
const db=new Pool({host:process.env.DB_HOST,port:5432,user:process.env.DB_USER,password:process.env.DB_PASSWORD,database:process.env.DB_NAME});
(async()=>{
 await db.query(fs.readFileSync('/app/db/init.sql','utf8'));
 const hash=await bcrypt.hash('PSI-test-2026',10);
 const teacher=(await db.query('INSERT INTO users(username,password,role,firstname,lastname,email) VALUES($1,$2,$3,$4,$5,$6) RETURNING id',['psi_teacher',hash,'teacher','PSI','Teacher','teacher@psi.invalid'])).rows[0].id;
 for(let i=1;i<=10;i++) await db.query('INSERT INTO users(username,password,role,firstname,lastname,email) VALUES($1,$2,$3,$4,$5,$6)',[`psi_student${i}`,hash,'student','PSI',`Student ${i}`,`student${i}@psi.invalid`]);
 for(let i=1;i<=50;i++) await db.query('INSERT INTO subjects(code,name,credits,semester,year,teacher_id) VALUES($1,$2,5,1,1,$3)',[`PSI${i}`,`PSI Course ${i}`,teacher]);
 await db.end();
})().catch(async()=>{await db.end();process.exit(1)});
