// Synthetic fixture only; no application source changes.
const {PrismaClient} = require('/app/node_modules/@prisma/client');
const bcrypt = require('/app/node_modules/bcrypt');
const db = new PrismaClient();
(async () => {
 const hash = await bcrypt.hash('PSI-test-2026',10);
 const teacher = await db.user.create({data:{email:'teacher@psi.invalid',passwordHash:hash,role:'TEACHER',firstName:'PSI',lastName:'Teacher',teacher:{create:{title:'Ing.',department:'PSI'}}},include:{teacher:true}});
 for(let i=1;i<=10;i++) await db.user.create({data:{email:`student${i}@psi.invalid`,passwordHash:hash,role:'STUDENT',firstName:'PSI',lastName:`Student ${i}`,student:{create:{studentIdCode:`PSI${i}`,enrollmentYear:2026}}}});
 for(let i=1;i<=50;i++) await db.course.create({data:{code:`PSI${i}`,name:`PSI Course ${i}`,credits:5,department:'PSI',semester:'Winter 2026',capacity:30,teacherId:teacher.teacher.id,dayOfWeek:1,timeSlot:'08:00-09:30',room:'PSI101'}});
 if(await db.course.count()!==50 || await db.user.count({where:{role:'STUDENT'}})!==10) throw new Error('Fixture count mismatch');
 await db.$disconnect();
})().catch(async()=>{await db.$disconnect();process.exit(1)});
