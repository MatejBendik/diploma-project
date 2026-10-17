const {Pool}=require('/app/node_modules/pg');const bcrypt=require('/app/node_modules/bcrypt');const fs=require('fs');
const db=new Pool({host:process.env.DB_HOST,port:5432,user:process.env.DB_USER,password:process.env.DB_PASSWORD,database:process.env.DB_NAME});
(async()=>{
 await db.query(fs.readFileSync('/experiment-seeds/yjuaa-schema.sql','utf8'));
 await db.query('TRUNCATE users, courses CASCADE');
 const hash=await bcrypt.hash('PSI-test-2026',10);
 for(let i=1;i<=10;i++)await db.query('INSERT INTO users(email,password_hash,first_name,last_name,role) VALUES($1,$2,$3,$4,$5)',[`student${i}@psi.invalid`,hash,'PSI',`Student ${i}`,'student']);
 for(let i=1;i<=50;i++)await db.query('INSERT INTO courses(code,name,credits,semester) VALUES($1,$2,5,$3)',[`PSI${i}`,`PSI Course ${i}`,'Winter 2026']);
 await db.end();
})().catch(async()=>{await db.end();process.exit(1)});
