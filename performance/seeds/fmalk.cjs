const {sequelize}=require('/app/config/database');
const names=['User','Subject','Enrollment','Grade','Schedule','ScheduleSelection','Exam','ExamEnrollment','DormitoryApplication','DormitoryPayment'];
const models={};for(const name of names)models[name]=require(`/app/models/${name}`);
for(const m of Object.values(models))if(m.associate)m.associate(models);
(async()=>{
 await sequelize.query("TRUNCATE users, subjects CASCADE");
 for(let i=1;i<=10;i++) await models.User.create({login:`psi_student${i}`,password:'PSI-test-2026',email:`student${i}@psi.invalid`,firstName:'PSI',lastName:`Student ${i}`,role:'student'});
 for(let i=1;i<=50;i++) await models.Subject.create({code:`PSI${i}`,name:`PSI Course ${i}`,credits:5});
 await sequelize.close();
})().catch(async()=>{await sequelize.close();process.exit(1)});
