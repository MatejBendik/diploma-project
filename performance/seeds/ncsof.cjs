const {PrismaClient}=require('/app/node_modules/@prisma/client');
const bcrypt=require('/app/node_modules/bcrypt');
const db=new PrismaClient();
(async()=>{
 const password=await bcrypt.hash('PSI-test-2026',10);
 for(let i=1;i<=10;i++) await db.user.create({data:{email:`student${i}@psi.invalid`,password,role:'STUDENT',firstName:'PSI',lastName:`Student ${i}`}});
 for(let i=1;i<=50;i++) await db.course.create({data:{code:`PSI${i}`,name:`PSI Course ${i}`,credits:5,semester:'WINTER',capacity:30}});
 if(await db.course.count()!==50)throw Error('Count mismatch');
 await db.$disconnect();
})().catch(async()=>{await db.$disconnect();process.exit(1)});
