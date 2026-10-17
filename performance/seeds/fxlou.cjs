const db=require('/app/backend/db');
const bcrypt=require('/app/node_modules/bcrypt');
(async()=>{
 db.pragma('foreign_keys = OFF');
 for(const t of db.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").all()) db.exec(`DELETE FROM "${t.name}"`);
 db.pragma('foreign_keys = ON');
 const hash=await bcrypt.hash('PSI-test-2026',10);
 const teacher=db.prepare('INSERT INTO users(email,name,role,password_hash) VALUES(?,?,?,?)').run('teacher@psi.invalid','PSI Teacher','teacher',hash).lastInsertRowid;
 const ids=[];
 for(let i=1;i<=10;i++) ids.push(db.prepare('INSERT INTO users(email,name,role,password_hash,first_name,last_name,year) VALUES(?,?,?,?,?,?,?)').run(`student${i}@psi.invalid`,`PSI Student ${i}`,'student',hash,'PSI',`Student ${i}`,'1').lastInsertRowid);
 const courses=[];
 for(let i=1;i<=50;i++) courses.push(db.prepare('INSERT INTO courses(code,title,capacity,teacher_id) VALUES(?,?,?,?)').run(`PSI${i}`,`PSI Course ${i}`,30,teacher).lastInsertRowid);
 for(let i=0;i<10;i++) {
  const cid=courses[i];
  db.prepare('INSERT INTO slots(course_id,room,day_of_week,start_time,end_time,teacher_id) VALUES(?,?,?,?,?,?)').run(cid,'PSI101',i%5+1,'08:00','09:30',teacher);
  for(const uid of ids) db.prepare('INSERT INTO enrollments(user_id,course_id,slot_id) VALUES(?,?,NULL)').run(uid,cid);
 }
 if(db.prepare('SELECT count(*) n FROM courses').get().n!==50)throw Error('Count mismatch');
 db.close();
})().catch(()=>process.exit(1));
