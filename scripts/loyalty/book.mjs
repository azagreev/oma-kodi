import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {execFile} from 'node:child_process';
import {createRequire} from 'node:module';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {promisify} from 'node:util';

const root = await fs.realpath(fileURLToPath(new URL('../../', import.meta.url)));
async function checkedFile(file) {
  assert(!path.isAbsolute(file) && !file.split(/[\\/]/).includes('..'));
  const dest = path.resolve(root, file);
  assert(dest.startsWith(root + path.sep));
  let current = root;
  for (const part of path.relative(root, dest).split(path.sep)) {
    current = path.join(current, part);
    const st = await fs.lstat(current).catch(error => {
      if (error.code !== 'ENOENT') throw error;
    });
    if (!st) break;
    assert(!st.isSymbolicLink() && await fs.realpath(current) === current, 'Redirected path: ' + current);
    assert(current === dest ? st.isFile() && st.nlink === 1 : st.isDirectory(), 'Invalid path: ' + current);
  }
  return dest;
}
const mode = process.argv[2] ?? 'build';
assert(process.argv.length <= 3 && ['build', 'test', 'build-copy', 'test-copy', '--check-paths'].includes(mode),
  'Use build, test, build-copy, test-copy or --check-paths');
const copy = mode === 'build-copy' || mode === 'test-copy';
const work = copy ? 'build/loyalty-book/rebuild/' : 'build/loyalty-book/';
const journalPath = copy ? work + 'rebuilt.xlsx' : 'docs/finance/Oma-Kodi-loyalty.xlsx';
const output = await checkedFile(journalPath);
const stage = await checkedFile(work + 'journal.xlsx');
await checkedFile(work + 'journal.xlsx.inspect.ndjson');
const preview = await checkedFile(work + 'journal.png');
if (mode === '--check-paths') {
  console.log(JSON.stringify({output, stage, preview}));
  process.exit(0);
}
// The CommonJS resolver reads NODE_PATH. Import the resolved ES module by URL.
const require = createRequire(import.meta.url);
let artifactTool;
try {
  artifactTool = require.resolve('@oai/artifact-tool');
} catch (error) {
  if (error.code !== 'MODULE_NOT_FOUND') throw error;
  throw new Error('Set NODE_PATH to the Codex workspace node_modules containing @oai/artifact-tool. See scripts/README.md.', {cause: error});
}
const {FileBlob, Workbook, SpreadsheetFile} = await import(pathToFileURL(artifactTool).href);
await fs.mkdir(path.dirname(stage), {recursive:true});

const R = (s,a) => s.getRange(a);
const V = (s,a,v) => R(s,a).values=[[v]];
const F = (s,a,v) => R(s,a).formulas=[['='+v]];
const font = (color, bold=false, italic=false, size=10) => ({name:'Helvetica Neue',size,color,bold,italic});
const ink='#233B50',blue='#336B87',grey='#4C6270',light='#E4EFF3',plain='#F2F2F2',rule='#BCD1DB';
const count='#,##0;(#,##0);0;@', money='#,##0.00;(#,##0.00);0.00;@', pct='0.0%;(0.0%);0.0%;@';
const cols='CDEFGHIJKLMN'.split('');
const alert={fill:'#FCE5E3',font:{color:'#992721',bold:true}};
function line(s,row,label,style=font(grey,false,true)) {
  V(s,'B'+row,label);
  R(s,'B'+row).format.font=style;
}
function init(s,last,end,title,width) {
  s.showGridLines=false;
  const a=R(s,'A2:'+last+end);
  a.format={font:font(ink),rowHeight:14,verticalAlignment:'center',horizontalAlignment:'left'};
  R(s,'A2').format.columnWidth=2.83203125;
  R(s,'B2').format.columnWidth=width;
  R(s,'B2:'+last+'2').format.borders={bottom:{style:'thin',color:rule}};
  R(s,'B2').format.rowHeight=23;
  line(s,2,title,font(ink,true,false,14));
  line(s,3,s.name,font(blue,true));
  R(s,'B4').format.rowHeight=6;
}
function band(s,r,last,text) {
  V(s,'A'+r,'x');
  R(s,'A'+r).format={font:font('#BCCAD2'),horizontalAlignment:'center'};
  const span=R(s,'B'+r+':'+last+r);
  span.format.fill=light;
  span.format.borders={preset:'outside',style:'thin',color:rule};
  line(s,r,text,font(ink,true));
}
function input(s,addr,fmt,kind,min,max) {
  const range=R(s,addr);
  range.format={fill:'#FFF2CF',font:font('#174EAA'),horizontalAlignment:'right'};
  range.setNumberFormat(fmt);
  const rule=max===undefined ? {type:kind,operator:'greaterThanOrEqual',formula1:min}
     : {type:kind,operator:'between',formula1:min,formula2:max};
  s.dataValidations.add({range:addr,rule});
}
function results(s,addr,fmt,emphasis=false) {
  const range=R(s,addr);
  range.format={font:font('#000000',emphasis),horizontalAlignment:'right'};
  range.setNumberFormat(fmt);
  if (emphasis) {
    range.format.fill='#EDF4F7';
    range.format.borders={top:{style:'thin',color:rule}};
  }
}
function check(s,addr,formula) {
  R(s,addr).conditionalFormats.addCustom(formula,alert);
}
function journal(s) {
  init(s,'N',55,'Oma Kodi. Доход и загрузка дома по месяцам',49);
  R(s,'C2:N2').format.columnWidth=13;
  s.freezePanes.freezeRows(7);
  s.freezePanes.freezeColumns(2);
  line(s,5,'Год учёта',font(ink,true));
  input(s,'C5','0','whole',1901,9999);
  V(s,'D5','На новый год берите чистую копию. Пропуск означает, что данных пока нет. Ноль укажите, если его подтвердили.');
  R(s,'D5').format.font=font(grey,false,true);
  line(s,6,'Начните с пяти чисел за месяц. Ниже добавляйте только нужные данные. Храните общие итоги без имён, дат поездок и номеров брони.');
  R(s,'B7:N7').values=[['Ночи и деньги за месяц','Январь','Февраль','Март','Апрель','Май','Июнь','Июль','Август','Сентябрь','Октябрь','Ноябрь','Декабрь']];
  R(s,'B7:N7').format={fill:plain,font:font(ink,true),horizontalAlignment:'center'};
  V(s,'A7','x');
  R(s,'A7').format={font:font('#BCCAD2'),horizontalAlignment:'center'};
  const labels={
    8:'Доступные ночи, включая проданные',9:'Проданные ночи',
    10:'Жильё после скидок до комиссии, ₽',11:'Выручка от своих услуг, ₽',
    12:'Все переменные расходы, ₽',13:'Проверка данных за месяц',
    16:'Загрузка дома',17:'Жильё на проданную ночь (ADR), ₽',
    18:'Жильё на доступную ночь (RevPAR), ₽',19:'Маржинальный доход за месяц, ₽',
    20:'Маржинальный доход на доступную ночь, ₽',
    23:'Выезды за месяц',24:'Работа хозяев за месяц, ч',
    25:'Маржинальный доход за час, ₽',
    26:'Брони на начало месяца, ночей',27:'Доля ночей в бронях на начало месяца',
    28:'Проверка брони на начало месяца',
    31:'Вс–чт, доступно ночей',32:'Вс–чт, продано ночей',
    33:'Загрузка с воскресенья по четверг',34:'Загрузка в пятницу и субботу',35:'Проверка разбивки по дням',
    38:'Ночей во всех завершённых поездках',39:'Выручка за жильё по этим поездкам, ₽',
    40:'Повторные поездки',41:'Впервые по рекомендации',
    42:'Средняя длительность поездки, ночей',43:'Средний чек за жильё, ₽',44:'Проверка завершённых поездок'
  };
  for (const [r,text] of Object.entries(labels)) line(s,r,text,font(ink,['19','20','25','27'].includes(r),['13','28','35','44'].includes(r)));
  for (const r of [14,21,29,36,45,51]) R(s,'B'+r).format.rowHeight=6;
  band(s,15,'N','Показатели за месяц');
  band(s,22,'N','Нагрузка и брони на начало месяца');
  band(s,30,'N','Загрузка по дням недели');
  band(s,37,'N','Поездки по месяцу выезда');
  band(s,46,'N','Как считать');
  band(s,52,'N','Календарные пределы до закрытия дат');
  line(s,53,'Всего ночей и максимум выездов',font(ink));
  line(s,54,'Из них ночи пятницы и субботы',font(ink));
  line(s,55,'Из них ночи с воскресенья по четверг',font(ink));
  results(s,'C53:N55',count);
  input(s,'C8:N9',count,'whole',0,31);
  input(s,'C10:N12',money,'decimal',0);
  for (const r of [23,26,31,32,40,41]) input(s,'C'+r+':N'+r,count,'whole',0,31);
  input(s,'C24:N24','0.0','decimal',0);
  input(s,'C38:N38',count,'whole',0);
  input(s,'C39:N39',money,'decimal',0);
  for (const r of [13,28,35,44]) {
    const addr='C'+r+':N'+r;
    R(s,addr).format={font:font(grey,false,true),horizontalAlignment:'right'};
    check(s,addr,'C'+r+'<>""');
  }
  for (const r of [16,17,18,19,20,25,27,33,34,42,43]) {
    const fmt=[16,27,33,34].includes(r)?pct:r===42?'0.0':money;
    results(s,'C'+r+':N'+r,fmt,r===19);
  }
  for (const r of [16,27,33,34]) R(s,'C'+r+':N'+r).conditionalFormats.addCustom('C'+r+'="n.a."', {font:{color:'#7B8A93'}});
  R(s,'B19').format.fill='#EDF4F7';
  R(s,'B19').format.borders={top:{style:'thin',color:rule}};
  function row(r,fn){ R(s,'C'+r+':N'+r).formulas=[cols.map((c,i)=>'='+fn(c,i))]; }
  row(53,(c,i)=>{
    const last=i===11?'DATE($C$5,12,31)':`DATE($C$5,${i+2},0)`;
    return `IF(COUNT($C$5)=0,"",IF(OR($C$5<1901,$C$5>9999,INT($C$5)<>$C$5),"",DAY(${last})))`;
  });
  row(54,(c,i)=>{
    // Monday is 1. Count each weekday from its first occurrence in the month.
    const first=`WEEKDAY(DATE($C$5,${i+1},1),2)`;
    const occurrences=day=>`INT((${c}53+MOD(${first}+6-${day},7))/7)`;
    return `IF(${c}53="","",${occurrences(5)}+${occurrences(6)})`;
  });
  row(55,c=>`IF(${c}53="","",${c}53-${c}54)`);
  row(13,c=>`IF(COUNTA(${c}8:${c}12)=0,"",IF(${c}53="","Год",IF(COUNT(${c}8)=0,"Нужны ночи",IF(OR(${c}8>${c}53,${c}8<0,INT(${c}8)<>${c}8),"Ночи",IF(COUNT(${c}9)=0,"Нужны ночи",IF(OR(${c}9>${c}8,${c}9<0,INT(${c}9)<>${c}9),"Ночи",IF(OR(MIN(${c}10:${c}12)<0,AND(${c}9=0,${c}10>0)),"Суммы",IF(COUNT(${c}10:${c}12)<3,"Нужны ₽",""))))))))`);
  row(16,c=>`IF(OR(${c}13="Год",${c}13="Нужны ночи",${c}13="Ночи",COUNT(${c}8:${c}9)=0),"n.a.",IFERROR(${c}9/${c}8,"n.a."))`);
  row(17,c=>`IF(OR(COUNT(${c}8:${c}10)<3,${c}13="Год",${c}13="Ночи",${c}13="Суммы"),"",IFERROR(${c}10/${c}9,"n.a."))`);
  row(18,c=>`IF(${c}17="","",IFERROR(${c}10/${c}8,"n.a."))`);
  row(19,c=>`IF(OR(${c}13<>"",COUNT(${c}8:${c}12)<5),"",${c}10+${c}11-${c}12)`);
  row(20,c=>`IF(${c}19="","",IFERROR(${c}19/${c}8,"n.a."))`);
  row(25,c=>`IF(OR(${c}19="",COUNT(${c}24)=0,${c}24<0),"",IFERROR(${c}19/${c}24,"n.a."))`);
  row(27,c=>`IF(OR(${c}28<>"",COUNT(${c}26)=0),"n.a.",IFERROR(${c}26/${c}8,"n.a."))`);
  row(28,c=>`IF(COUNTA(${c}26)=0,"",IF(OR(COUNT(${c}8)=0,${c}13="Год",${c}13="Ночи"),"См. ночи",IF(COUNT(${c}26)=0,"Брони",IF(OR(${c}26>${c}8,${c}26<0,INT(${c}26)<>${c}26),"Брони",""))))`);
  row(33,c=>`IF(OR(${c}35<>"",COUNT(${c}31:${c}32)=0),"n.a.",IFERROR(${c}32/${c}31,"n.a."))`);
  row(34,c=>`IF(OR(${c}35<>"",COUNT(${c}31:${c}32)=0),"n.a.",IFERROR((${c}9-${c}32)/(${c}8-${c}31),"n.a."))`);
  row(35,c=>`IF(COUNTA(${c}31:${c}32)=0,"",IF(OR(COUNT(${c}8:${c}9)<2,${c}13="Год",${c}13="Ночи",COUNT(${c}31:${c}32)<2),"Нужны ночи",IF(OR(${c}31>${c}55,${c}8-${c}31>${c}54,INT(${c}31)<>${c}31,INT(${c}32)<>${c}32,${c}31>${c}8,${c}32>${c}9,${c}32>${c}31,${c}32<0,${c}9-${c}32>${c}8-${c}31),"Разбивка","")))`);
  row(42,c=>`IF(OR(${c}44="Выезды",${c}44="Год",COUNT(${c}38,${c}23)<2,${c}38<${c}23,${c}23<0),"",IFERROR(${c}38/${c}23,"n.a."))`);
  row(43,c=>`IF(OR(${c}44="Выезды",${c}44="Год",COUNT(${c}39,${c}23)<2,${c}39<0,${c}23<0),"",IFERROR(${c}39/${c}23,"n.a."))`);
  row(44,c=>`IF(COUNTA(${c}23,${c}38:${c}41)=0,"",IF(${c}53="","Год",IF(COUNT(${c}23)=0,"Нет выездов",IF(OR(${c}23<0,${c}23>${c}53,INT(${c}23)<>${c}23),"Выезды",IF(OR(MIN(${c}38:${c}41)<0,SUM(${c}40:${c}41)>${c}23,AND(COUNT(${c}38)>0,${c}38<${c}23),AND(${c}23=0,SUM(${c}38:${c}39)>0),COUNTA(${c}38:${c}41)<>COUNT(${c}38:${c}41)),"Поездки","")))))`);
  line(s,47,'Исключите закрытые для сдачи ночи. Ночи и выручку за проживание распределите по месяцам. Учтите комиссии, уборку, бельё и себестоимость услуг один раз.');
  line(s,48,'Маржинальный доход включает жильё и свои услуги за вычетом переменных расходов. Сложите часы всех хозяев. «n.a.» означает, что данных мало или делитель равен нулю.');
  line(s,49,'До начала месяца запишите число его ночей с подтверждённой бронью. Сохраните число даже после отмен. Ночь относите ко дню её начала. Пт–сб считаются по остатку.');
  line(s,50,'В строках 38–41 считайте целые поездки по выезду. Если гость уже был, учтите его только в повторных поездках. Чек учитывает жильё после скидок до комиссии.');
}
async function build() {
  const book=Workbook.create();
  const j=book.worksheets.add('Журнал');
  journal(j); book.recalculate();
  const data=await book.inspect({kind:'table',range:'Журнал!B16:C20',include:'values,formulas',tableMaxRows:5,tableMaxCols:2,maxChars:1400});
  console.log(data.ndjson);
  const scan=await book.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:12},summary:'Workbook errors'});
  console.log(scan.ndjson);
  const file=await SpreadsheetFile.exportXlsx(book);
  await file.save(stage);
  await promisify(execFile)('python', ['-B', '-m', 'scripts.loyalty.format_xlsx', stage], {cwd: root});
  await fs.rename(stage,await checkedFile(journalPath));
}

async function test() {
  const book=await SpreadsheetFile.importXlsx(await FileBlob.load(output));
  const j=book.worksheets.getItem('Журнал');
  function expect(s,cell,want) {
    const got=R(s,cell).values[0][0];
    assert(got===want || (want==='' && got===null) || (typeof want==='number' && typeof got==='number' && Math.abs(got-want)<1e-8), s.name+'!'+cell+' expected '+JSON.stringify(want)+' got '+JSON.stringify(got));
  }
  book.recalculate();
  const image=await book.render({sheetName:j.name,range:'A1:N55',scale:1,format:'png'});
  await fs.writeFile(preview,new Uint8Array(await image.arrayBuffer()));
  V(j,'C5',2028);
  for (const c of ['C','D','I','N']) {
    for (const r of [8,9,10,11,12,16,17,18,19,20,23,24,25,26,27,31,32,33,34,38,39,40,41,42,43]) expect(j,c+r,[16,27,33,34].includes(r)?'n.a.':'');
    R(j,c+'8:'+c+'12').values=[[29],[15],[90000],[3000],[18000]];
    R(j,c+'23:'+c+'24').values=[[4],[20]];
    V(j,c+'26',11);
    R(j,c+'31:'+c+'32').values=[[21],[10]];
    R(j,c+'38:'+c+'41').values=[[17],[104000],[1],[2]];
    book.recalculate();
    for (const [k,v] of [[13,''],[16,15/29],[17,6000],[18,90000/29],[19,75000],[20,75000/29],[25,3750],[27,11/29],[28,''],[33,10/21],[34,5/8],[35,''],[42,4.25],[43,26000],[44,'']]) expect(j,c+k,v);
  }
  V(j,'C5',2027);book.recalculate();expect(j,'D13','Ночи'); expect(j,'D16','n.a.'); expect(j,'N17',6000);
  V(j,'C12',null);book.recalculate();expect(j,'C13','Нужны ₽');expect(j,'C19','');expect(j,'C17',6000);
  V(j,'C12',0);book.recalculate();expect(j,'C13','');expect(j,'C19',93000);expect(j,'C20',93000/29);
  V(j,'C9',30);book.recalculate();expect(j,'C13','Ночи');expect(j,'C19','');
  R(j,'C9:C12').values=[[0],[0],[0],[0]];book.recalculate();
  expect(j,'C16',0);expect(j,'C17','n.a.');expect(j,'C18',0);expect(j,'C19',0);
  V(j,'C8',0);book.recalculate();expect(j,'C16','n.a.');expect(j,'C20','n.a.');
  V(j,'C23',2);book.recalculate();expect(j,'C44','Поездки');expect(j,'C16','n.a.');
  V(j,'N26',30);book.recalculate();expect(j,'N28','Брони');expect(j,'N27','n.a.');expect(j,'N19',75000);
  V(j,'N32',4);book.recalculate();expect(j,'N35','Разбивка');expect(j,'N34','n.a.');
  V(j,'N24',0);book.recalculate();expect(j,'N25','n.a.');expect(j,'N20',75000/29);
  const febCases = [
    [28,10,18,0,15,31], [30,null,null,null,15,31], [28,null,null,null,15,28],
    [null,null,null,null,null,31], [27,8,18,0,15,25], [26,5,21,3,15,24], [26,5,18,3,15,25]
  ];
  const sample = [];
  for (const [available,sold,weekdayAvail,weekdaySold,booked,leaves] of febCases) {
    R(j,'D8:D12').values=[[available],[sold],[null],[null],[null]];
    R(j,'D31:D32').values=[[weekdayAvail],[weekdaySold]];
    V(j,'D26',booked);V(j,'D23',leaves);
    R(j,'D38:D41').values=[[leaves],[6000*leaves],[null],[null]];
    book.recalculate();
    sample.push([13,27,28,33,34,35,42,43,44].map(row=>R(j,'D'+row).values[0][0]));
  }
  console.log('February 2027: D13 D27 D28 D33 D34 D35 D42 D43 D44', JSON.stringify(sample));
  assert.deepEqual(sample[0].slice(3,6),['n.a.','n.a.','Разбивка']);
  assert.equal(sample[1][1],'n.a.');
  assert.equal(sample[2][1],15/28);
  assert.deepEqual(sample[3].slice(-3),['','','Выезды']);
  assert.deepEqual(sample[4].slice(3,6),['n.a.','n.a.','Разбивка']);
  assert.deepEqual(sample[5].slice(3,6),['n.a.','n.a.','Разбивка']);
  assert.deepEqual(sample[6].slice(3,6),[3/18,2/8,'']);
  assert.deepEqual(sample[2].slice(-3),[1,6000,'']);
  for (const year of [1901,2000,2026,2027,2028,2100,9999]) {
    V(j,'C5',year);
    book.recalculate();
    cols.forEach((c,i)=>{
      const days=new Date(Date.UTC(year,i+1,0)).getUTCDate();
      const weekend=Array.from({length:days},(_,d)=>new Date(Date.UTC(year,i,d+1)).getUTCDay()).filter(day=>day===5 || day===6).length;
      expect(j,c+'53',days);expect(j,c+'54',weekend);expect(j,c+'55',days-weekend);
    });
  }
  console.log('Saved-file recalculation tests passed, including 84 independent calendar checks.');
}
if (mode === 'test' || mode === 'test-copy') await test(); else await build();
