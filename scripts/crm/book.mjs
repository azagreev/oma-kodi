// The Python entry point owns all writes. JS returns the workbook and previews in memory.
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import path from 'node:path';
import assert from 'node:assert/strict';

const base = path.dirname(path.dirname(process.execPath));
const pkg = createRequire(import.meta.url).resolve('@oai/artifact-tool', { paths: [base] });
const { Workbook, SpreadsheetFile, FileBlob } = await import(pathToFileURL(pkg));
const [mode, file] = process.argv.slice(2);
const demo = mode === 'demo';
const G = 'Гости', L = 'Обращения', B = 'Бронирования', A = 'Действия', P = 'Разрешения';
const start = 'Сводка', ref = 'Справочники';
const cap = name => name === A ? 500 : 200;
const col = i => String.fromCharCode(66 + i);
const dates = (day, hour = 0) => Date.UTC(2027, 5, day, hour) / 86400000 + 25569;
const dict = {
  House: ['Дом', 'Red', 'White'],
  Channel: ['Связь', 'Телефон', 'Telegram', 'MAX', 'Почта', 'СМС', 'Чат площадки', 'Сайт'],
  Origin: ['Первое касание', 'Поиск', 'Карты', 'Рекомендация', 'Повторный визит', 'Авито', 'Суточно.ру', 'Другое', 'Неизвестно'],
  Stage: ['Обращение', 'Новое', 'Уточнение', 'Предложение', 'Бронь', 'Отказ'],
  Booking: ['Статус брони', 'Запрос', 'Резерв', 'Подтверждена', 'Заезд', 'Завершена', 'Закрыто', 'Отменена'],
  Sale: ['Канал продажи', 'Напрямую', 'Авито', 'Суточно.ру', 'Другая площадка'],
  Payment: ['Предоплата', 'Нет сведений', 'На проверке', 'Подтверждена', 'Возврат'],
  Credit: ['Лимит на поездку', 'Нет', 'Запрошен', 'Одобрен', 'Одобрен и сформирован', 'Истёк', 'Выдан кредит'],
  Event: ['Тип действия', 'Ответ', 'Баня', 'План', 'Уборка', 'Сообщение', 'Предоплата', 'Лимит', 'Выдача', 'Доплата', 'Возврат', 'Перенос', 'Отмена', 'Другое'],
  Task: ['Задача', 'Открыта', 'В работе', 'Выполнена', 'Отменена'],
  Sauna: ['Сеанс бани', 'Запрос', 'Резерв', 'Подтверждён', 'Проведён', 'Отменён'],
  Purpose: ['Цель', 'Связь по поездке', 'Личный план', 'Новости', 'Отзывы'],
  Choice: ['Выбор гостя', 'Неизвестно', 'Согласие', 'Отказ', 'Отозвано'],
  Stop: ['Запрет повтора', 'Да', 'Нет'],
};
const channels = { GuestIDs:G, LeadIDs:L, BookingIDs:B };
const fk = (key,c='B') => `'${key}'!$${c}$6:$${c}$${5+cap(key)}`;
const names = {};
const badKey = v => `OR(${v}="",SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(${v},"*",""),"?",""),"~","")<>${v})`;
const invalid = (t,v) => `OR(${badKey(v)},COUNTIF(${fk(t)},${v})<>1)`;
const get = (t,v,c) => `INDEX(${fk(t,c)},MATCH(${v},${fk(t)},0))`;
const choose = (conditions, otherwise='""') => conditions.reduceRight((result,[test,msg])=>`IF(${test},"${msg}",${result})`,otherwise);
const local = (s,c) => `$${c}$6:$${c}$${cap(s)+5}`;
const eventCount = (r,type,extra='') => `COUNTIFS(${fk(A,'D')},B${r},${fk(A,'F')},"${type}"${extra})`;
const plans = r => eventCount(r,'План');
const livePlans = r => eventCount(r,'План',`,${fk(A,'J')},"<>Отменена"`);
const planTrigger = r => `OR(M${r}="Подтверждена",N${r}="Одобрен и сформирован")`;
function checks(s, r, last, rules) {
  return `=IF(COUNTA(B${r},D${r}:${last}${r})=0,"",` + choose([
    [badKey('B'+r),'Проверьте ID'],
    [`COUNTIF(${local(s,'B')},B${r})<>1`,'Повтор ID'],
    ...rules
  ],'"Внесено"')+')';
}
const sheets = [
  {
    name:G, id:'Guests', title:'Контакты гостей', last:'F',
    fields:['ID гостя','Проверка','Способ связи','Ключ контакта','Дата создания'],
    types:{D:'Channel',F:'date'},
    sample:[['G001',null,'Telegram','DEMO-A',dates(1)],['G002',null,'Чат площадки','DEMO-B',dates(1)]],
    calc:r=>({C:checks(G,r,'F',[[`OR(D${r}="",E${r}="",COUNT(F${r})<>1)`,'Заполните карточку'],
      [`COUNTIF($E$6:$E$205,E${r})>1`,'Сверьте контакт']])})
  },
  {
    name:L, id:'Leads', title:'Запросы на проживание', last:'M',
    fields:['ID обращения','Проверка','ID гостя','Дата запроса','Дом','Первое касание','Канал обращения','Даты или сезон','Стадия','Причина отказа','Срок ответа','Ответственный'],
    types:{D:'GuestIDs',E:'date',F:'House',G:'Origin',H:'Channel',J:'Stage',L:'time'},
    sample:[
      ['Q001',null,'G001',dates(1),'Red','Поиск','Telegram','4–6 июня','Бронь',null,null,'Хозяин'],
      ['Q002',null,'G002',dates(1),'White','Карты','Чат площадки','4–7 июня','Бронь',null,null,'Хозяин'],
      ['Q003',null,'G001',dates(2),'Red','Повторный визит','Телефон','Лето','Уточнение',null,dates(3,14),'Дежурный']],
    calc:r=>({C:checks(L,r,'M',[
      [invalid(G,'D'+r),'Сверьте гостя'],
      [`OR(COUNT(E${r})<>1,COUNTBLANK(G${r}:J${r})>0,M${r}="")`,'Дополните запрос'],
      [`AND(J${r}="Отказ",K${r}="")`,'Укажите причину'],
      [`AND(J${r}="Бронь",COUNTIF(${fk(B,'D')},B${r})=0)`,'Нет брони'],
      [`AND(J${r}<>"Отказ",J${r}<>"Бронь",COUNT(L${r})=0)`,'Назначьте срок']
    ])})
  },
  {
    name:B,id:'Bookings',title:'Ночи по каждому дому',last:'N',
    fields:['ID брони','Проверка','ID обращения','Дом','Заезд','Выезд','Статус брони','Канал продажи','Внешний ID','Резерв до','Состав группы','Предоплата','Лимит на поездку','Ночей','Пересечение ночей','Личный план','ID гостя','Блокирует ночи (1)'],
    types:{D:'LeadIDs',E:'House',F:'date',G:'date',H:'Booking',I:'Sale',K:'time',M:'Payment',N:'Credit'},
    sample:[
      ['B001',null,'Q001','Red',dates(4),dates(6),'Подтверждена','Напрямую',null,null,'Двое','Подтверждена','Нет'],
      ['B002',null,'Q002','White',dates(4),dates(7),'Резерв','Авито','DEMO-42',dates(3,15),'Семья','На проверке','Нет'],
      ['B003',null,null,'Red',dates(6),dates(8),'Закрыто']],
    calc:r=>({
      C:checks(B,r,'N',[
        [`OR(AND(E${r}<>"Red",E${r}<>"White"),H${r}="",O${r}="")`,'Дом, статус или даты'],
        [`AND(H${r}<>"Закрыто",${invalid(L,'D'+r)})`,'Сверьте обращение'],
        [`AND(H${r}<>"Закрыто",${invalid(G,'R'+r)})`,'Сверьте гостя'],
        [`AND(H${r}="Закрыто",OR(${plans(r)}>0,${eventCount(r,'Баня')}>0))`,'Гостевая задача'],
        [`Q${r}="План без основания"`,'План без основания'],
        [`Q${r}="Дубль плана"`,'Дубль плана'],
        [`AND(H${r}<>"Закрыто",OR(I${r}="",L${r}="",M${r}="",N${r}=""))`,'Дополните бронь'],
        [`AND(H${r}<>"Закрыто",I${r}<>"Напрямую",${badKey('J'+r)})`,'Нужен внешний ID'],
        [`AND(J${r}<>"",COUNTIFS($I$6:$I$205,I${r},$J$6:$J$205,J${r})>1)`,'Повтор на площадке'],
        [`AND(H${r}="Резерв",COUNT(K${r})=0)`,'Нет срока резерва'],
        [`P${r}="Конфликт"`,'Сверьте ночи']
      ]),
      O:`=IF(COUNT(F${r}:G${r})=2,IF(AND(G${r}>F${r},F${r}>0,INT(G${r})=G${r},INT(F${r})=F${r}),G${r}-F${r},""),"")`,
      P:`=IF(OR(S${r}="",H${r}="Отменена"),"",IF(COUNTIFS($E$6:$E$205,E${r},$S$6:$S$205,1,$F$6:$F$205,"<"&G${r},$G$6:$G$205,">"&F${r})>S${r},"Конфликт","Нет в журнале"))`,
      Q:`=IF(OR(B${r}="",H${r}=""),"",`+choose([
        [`H${r}="Отменена"`,'Остановить'],
        [`AND(H${r}="Закрыто",${plans(r)}>0)`,'Нужна гостевая бронь'],
        [`H${r}="Закрыто"`,''],
        [invalid(G,'R'+r),'Нужна гостевая бронь'],
        [`AND(${livePlans(r)}>0,NOT(${planTrigger(r)}),N${r}<>"Выдан кредит")`,'План без основания'],
        [`${livePlans(r)}>1`,'Дубль плана'],
        [`AND(${plans(r)}>0,${livePlans(r)}=0)`,'План отменён'],
        [`H${r}="Завершена"`,'Завершено'],
        [`${livePlans(r)}=1`,'Сверить версию'],
        [planTrigger(r),'Подготовить один']
      ],'"Ждать основания"')+')',
      R:`=IF(${invalid(L,'D'+r)},"",IF(${get(L,'D'+r,'D')}="","",${get(L,'D'+r,'D')}))`,
      S:`=IF(OR(O${r}="",E${r}="",H${r}=""),"",IF(OR(H${r}="Запрос",H${r}="Отменена"),0,1))`
    })
  },
  {
    name:A,id:'Events',title:'Задачи и общее расписание бани',last:'P',
    fields:['ID действия','Проверка','ID брони','ID обращения','Тип действия','Ответственный','Срок','Задача','Статус задачи','Результат','Версия плана','Начало сеанса','Конец сеанса','Подготовка, мин','Статус сеанса','Дом','Занято до','Проверка бани'],
    types:{D:'BookingIDs',E:'LeadIDs',F:'Event',H:'time',J:'Task',L:'positive',M:'time',N:'time',O:'minutes',P:'Sauna'},
    sample:[
      ['A001',null,'B001',null,'План','Хозяин',dates(3,18),'Проверить план','В работе',null,1],
      ['A002',null,'B001',null,'Баня','Хозяин',dates(4,16),'Подготовить баню','Открыта',null,null,dates(4,18),dates(4,20),30,'Подтверждён'],
      ['A003',null,'B002',null,'Баня','Хозяин',dates(3,17),'Уточнить окно','Открыта',null,null,dates(4,20),dates(4,22),30,'Запрос'],
      ['A004',null,null,'Q003','Ответ','Дежурный',dates(3,14),'Уточнить даты','Открыта']],
    calc:r=>({
      C:checks(A,r,'P',[
        [`OR(AND(D${r}="",E${r}=""),AND(D${r}<>"",E${r}<>""))`,'Одна связь на строку'],
        [`AND(D${r}<>"",${invalid(B,'D'+r)})`,'Сверьте бронь'],
        [`AND(E${r}<>"",${invalid(L,'E'+r)})`,'Сверьте обращение'],
        [`OR(COUNTBLANK(F${r}:J${r})>0,COUNT(H${r})=0)`,'Дополните задачу'],
        [`AND(OR(F${r}="План",F${r}="Баня"),D${r}="")`,'Нужна бронь'],
        [`IF(D${r}="",FALSE,AND(${get(B,'D'+r,'H')}="Отменена",OR(AND(F${r}="Баня",P${r}<>"Отменён"),AND(OR(F${r}="План",F${r}="Сообщение"),J${r}<>"Выполнена",J${r}<>"Отменена"))))`,'Бронь отменена'],
        [`IF(OR(F${r}="Баня",F${r}="План"),OR(${get(B,'D'+r,'H')}="Закрыто",${get(B,'D'+r,'H')}="",${get(B,'D'+r,'Q')}="Нужна гостевая бронь"),FALSE)`,'Нужна гостевая бронь'],
        [`IF(AND(F${r}="План",J${r}<>"Отменена"),${get(B,'D'+r,'Q')}="План без основания",FALSE)`,'План без основания'],
        [`AND(F${r}="План",J${r}<>"Отменена",OR(L${r}="",L${r}<1))`,'Укажите версию'],
        [`AND(F${r}="Баня",S${r}<>"Нет в журнале",P${r}<>"Отменён")`,'Проверьте сеанс'],
        [`AND(J${r}="Выполнена",K${r}="")`,'Укажите результат']
      ]),
      Q:`=IF(${invalid(B,'D'+r)},"",IF(${get(B,'D'+r,'E')}="","",${get(B,'D'+r,'E')}))`,
      R:`=IF(AND(F${r}="Баня",OR(P${r}="Резерв",P${r}="Подтверждён",P${r}="Проведён"),COUNT(M${r}:N${r})=2,N${r}>M${r}),N${r}+IF(COUNT(O${r})=1,MAX(0,O${r})/1440,0),"")`,
      S:`=IF(OR(F${r}<>"Баня",P${r}="Отменён"),"",IF(OR(P${r}="",COUNT(M${r}:O${r})<>3,M${r}<=0,N${r}<=M${r},O${r}<0),"Уточните интервал",IF(COUNTIFS($M$6:$M$505,"<"&(N${r}+O${r}/1440),$R$6:$R$505,">"&M${r})>COUNT(R${r}),"Конфликт","Нет в журнале")))`
    })
  },
  {
    name:P,id:'Permissions',title:'Выбор гостя по каналу и цели',last:'L',
    fields:['ID записи','Проверка','ID гостя','Способ связи','Цель','Основание','Источник выбора','Дата выбора','Решение','Дата отзыва','Запрет повтора','Перед отправкой'],
    types:{D:'GuestIDs',E:'Channel',F:'Purpose',I:'date',J:'Choice',K:'date',L:'Stop'},
    sample:[['P001',null,'G001','Telegram','Личный план','Выбор гостя','Пример А',dates(1),'Согласие',null,'Нет'],
      ['P002',null,'G002','Чат площадки','Новости','Выбор гостя','Пример Б',dates(1),'Отозвано',dates(2),'Да']],
    calc:r=>({
      C:checks(P,r,'L',[
        [invalid(G,'D'+r),'Сверьте гостя'],
        [`OR(COUNTBLANK(E${r}:J${r})>0,L${r}="",COUNT(I${r})=0)`,'Дополните выбор'],
        [`AND(J${r}="Отозвано",COUNT(K${r})=0)`,'Нет даты отзыва'],
        [`AND(K${r}<>"",OR(K${r}<I${r},J${r}<>"Отозвано"))`,'Сверьте отзыв'],
        [`COUNTIFS($D$6:$D$205,D${r},$E$6:$E$205,E${r},$F$6:$F$205,F${r})>1`,'Повтор выбора']
      ]),
      M:`=IF(C${r}="","",IF(AND(C${r}="Внесено",J${r}="Согласие",K${r}="",L${r}="Нет"),"Сверить вручную","Не отправлять"))`
    })
  }
];

const font=(color='#233B50',bold=false,size=10)=>({name:'Helvetica Neue',size,bold,color});
const warning={fill:'#FCE0DB',font:{bold:true,color:'#8A2E23'}};
const bounds={};
function layout(sheet,title,widths,rows) {
  const last=col(widths.length-1);
  bounds[sheet.name]=last;
  sheet.showGridLines=false;
  const area=sheet.getRange(`B2:${last}${rows}`);
  area.format={font:font(),verticalAlignment:'center',rowHeight:14};
  sheet.getRange('A1').format.columnWidth=2.83203125;
  widths.forEach((w,i)=>sheet.getRange(col(i)+'2').format.columnWidth=w);
  const top=sheet.getRange('B2:'+last+'2');
  top.format.borders={bottom:{style:'thin',color:'#9DBCCD'}};
  top.format.rowHeight=24;
  sheet.getRange('B2').values=[[title]];
  sheet.getRange('B2').format.font=font('#233B50',true,14);
  sheet.getRange('B3').values=[[sheet.name]];
  sheet.getRange('B3').format.font=font('#336B87',true);
  sheet.getRange('A5').values=[['x']];
  sheet.getRange('A5').format.font=font('#ABC5CF');
}
function header(sheet,row,fields){
  const h=sheet.getRange('B'+row+':'+col(fields.length-1)+row);
  h.values=[fields];
  h.format={fill:'#233B50',font:font('#FFFFFF',true),horizontalAlignment:'center',
    borders:{insideVertical:{style:'thin',color:'#FFFFFF'}}};
}
function build(){
  const wb=Workbook.create();
  const summary=wb.worksheets.add(start);
  for(const {name} of sheets)wb.worksheets.add(name);
  const lookup=wb.worksheets.add(ref);
  const lists=Object.values(dict);
  layout(lookup,'Значения для выбора',lists.map(v=>Math.max(...v.map(x=>x.length))+7),20);
  header(lookup,5,lists.map(v=>v[0]));
  lists.forEach(([_,...items],i)=>{
    const c=col(i);
    lookup.getRange(c+'6:'+c+(5+items.length)).values=items.map(v=>[v]);
    names[Object.keys(dict)[i]]=`'${ref}'!$${c}$6:$${c}$${items.length+5}`;
  });
  for (const [key,value] of Object.entries(channels))names[key]=fk(value);
  const rules={};
  for(const {name,id,title,fields,types,last,sample,calc} of sheets){
    const sh=wb.worksheets.getItem(name), end=cap(name)+5, right=col(fields.length-1);
    const widths=fields.map((label,i)=>Math.max(18,label.length+7,...sample.map(row=>String(row[i]??'').length+4),
      i===1?29:0,types[col(i)]==='time'?23:0,dict[types[col(i)]]?.reduce((w,v)=>Math.max(w,v.length+6),0)??0,col(i)>last?25:0));
    layout(sh,title,widths,end);
    header(sh,5,fields);
    const table=sh.tables.add('B5:'+right+end,true,id);
    table.style='TableStyleLight1';
    table.showFilterButton=true;
    header(sh,5,fields);
    for(let i=0;i<fields.length;i++){
      const c=col(i), t=types[c], rg=sh.getRange(c+'6:'+c+end);
      const output=c==='C'||c>last;
      rg.format.fill=output?'#EBF3F6':(i%2?'#FFF4CD':'#FFF9E7');
      rg.format.font=font(output?'#233B50':'#144E9A');
      if(t==='date'||t==='time'||t==='positive'||t==='minutes'||(name===A&&c==='R')||(name===B&&['S','O'].includes(c))){
        rg.setNumberFormat(t==='date'?'dd"."mm"."yyyy':t==='time'||c==='R'?'dd"."mm"."yyyy hh:mm':'0');
        rg.format.horizontalAlignment='right';
      } else if(!output) rg.setNumberFormat('@');
      if(t && !['date','time','positive','minutes'].includes(t))rg.dataValidation={rule:{type:'list',formula1:t}};
      if(t) (rules[name]??={})[c+'6:'+c+end]=t;
    }
    if(demo) sh.getRange('B6:'+last+(5+sample.length)).values=sample.map(row=>row.concat(Array(last.charCodeAt()-65-row.length).fill(null)));
    const formulas=Array.from({length:cap(name)},(_,i)=>calc(i+6));
    for(const key of Object.keys(formulas[0])){
      sh.getRange(key+'6:'+key+end).formulas=formulas.map(row=>[row[key]]);
    }
    sh.getRange('C6:C'+end).conditionalFormats.addCustom('AND(C6<>"",C6<>"Внесено")',warning);
    if(name===B||name===A||name===P){
      const c=name===A?'S':name===B?'P':'M';
      sh.getRange(c+'6:'+c+end).conditionalFormats.addCustom(c+'6="'+(name===P?'Не отправлять':'Конфликт')+'"',warning);
    }
    sh.freezePanes.freezeRows(5);
    sh.freezePanes.freezeColumns(3);
  }
  layout(summary,demo?'Oma Kodi. Учебный пример с вымышленными данными':'Oma Kodi. Журнал двух домов',[34,15,83],23);
  summary.tabColor='#336B87';
  header(summary,5,['Что проверить','Строк','Где искать']);
  const stats=[
    ['Открытые задачи',`=COUNTIF(${fk(A,'J')},"Открыта")+COUNTIF(${fk(A,'J')},"В работе")`,'На листе «Действия» отберите открытые задачи и задачи в работе.'],
    ['Конфликт ночей',`=COUNTIF(${fk(B,'P')},"Конфликт")`,'Сверьте заезд и выезд в бронированиях одного дома.'],
    ['Конфликт в бане',`=COUNTIF(${fk(A,'S')},"Конфликт")`,'На листе «Действия» сравните оба дома с учётом подготовки.'],
    ['Планы к подготовке',`=COUNTIF(${fk(B,'Q')},"Подготовить один")`,'Проверьте основание и заведите одну задачу на поездку.'],
    ['Запреты на отправку',`=COUNTIF(${fk(P,'M')},"Не отправлять")`,'Проверьте разрешение для конкретного гостя, канала и цели.'],
  ];
  stats.forEach(([label,formula,tip],i)=>{
    summary.getRange('B'+(6+i)+':D'+(6+i)).values=[[label,null,tip]];
    summary.getRange('C'+(6+i)).formulas=[[formula]];
  });
  summary.getRange('C6:C10').format={fill:'#EBF3F6',font:font('#233B50',true),horizontalAlignment:'right'};
  summary.getRange('C7:C8').conditionalFormats.addCustom('C7>0',warning);
  header(summary,12,['Порядок работы','Код','Как внести запись']);
  summary.getRange('A12').values=[['x']];
  summary.getRange('A12').format.font=font('#ABC5CF');
  summary.getRange('B13:D21').values=[
    ['Гости','G001','Используйте ключ защищённого контакта. Не вносите телефоны.'],
    ['Обращения','Q001','Выберите гостя. Разделите первое касание и канал обращения.'],
    ['Бронирования','B001','Выберите обращение и дом. День выезда не занимает ночь.'],
    ['Действия','A001','Укажите одну связь. Для сеанса бани выберите бронь.'],
    ['Разрешения','P001','Без подтверждённого выбора не отправляйте сообщения.'],
    ['Перед подтверждением',null,'Проверьте календарь и все предупреждения. Счётчики учитывают строки.'],
    ['Границы журнала',null,'Вводите строки с 6 по 205, на листе «Действия» по 505 включительно.'],
    ['Новая запись',null,'Задайте уникальный код вручную. Сохраняйте код при сортировке.'],
    ['Проверка оплаты',null,'Записи в книге не проводят платежи и не подтверждают поступление.']
  ];
  summary.getRange('B13:B21').format.font=font('#336B87',true);
  return {wb,rules};
}
async function main(){
  if(mode==='check'){
    const wb=await SpreadsheetFile.importXlsx(await FileBlob.load(file));
    const read=(s,c)=>wb.worksheets.getItem(s).getRange(c).values[0][0];
    const set=(s,c,v)=>{wb.worksheets.getItem(s).getRange(c).values=[[v]];wb.recalculate()};
    wb.recalculate();
    assert.equal(read(start,'C8'),1);
    assert.equal(read(start,'C7'),0);
    set(A,'O7',0);assert.equal(read(start,'C8'),0);
    set(A,'O7',null);assert.equal(read(A,'S7'),'Уточните интервал');
    set(A,'O7',30);assert.equal(read(start,'C8'),1);
    set(B,'G6',dates(7));assert.equal(read(start,'C7'),2);
    set(B,'E8','White');assert.equal(read(B,'P6'),'Нет в журнале');
    set(B,'E8','Red');assert.equal(read(B,'P6'),'Конфликт');
    set(B,'H6','Отменена');assert.equal(read(start,'C7'),0);
    assert.equal(read(B,'Q6'),'Остановить');
    assert.equal(read(A,'C7'),'Бронь отменена');
    set(A,'P7','Отменён');assert.equal(read(start,'C8'),0);
    set(A,'P7','Подтверждён');
    set(B,'H6','Подтверждена');set(B,'G6',dates(6));
    assert.equal(read(start,'C7'),0);
    assert.equal(read(start,'C8'),1);
    set(G,'B7','G001');assert.equal(read(L,'C6'),'Сверьте гостя');
    set(G,'B7','G002');assert.equal(read(L,'C6'),'Внесено');
    set(P,'K6',dates(2));assert.equal(read(P,'M6'),'Не отправлять');
    set(P,'K6',null);assert.equal(read(P,'M6'),'Сверить вручную');
    set(B,'N7','Одобрен');assert.equal(read(start,'C9'),0);
    set(B,'N7','Одобрен и сформирован');assert.equal(read(start,'C9'),1);
    set(B,'M7','Подтверждена');assert.equal(read(start,'C9'),1);
    set(B,'M7','На проверке');set(B,'N7','Нет');assert.equal(read(start,'C9'),0);
    set(A,'D6','B002');
    assert.equal(read(A,'C6'),'План без основания');
    assert.equal(read(B,'Q7'),'План без основания');
    assert.equal(read(B,'C7'),'План без основания');
    set(B,'N7','Одобрен');assert.equal(read(A,'C6'),'План без основания');
    set(B,'N7','Одобрен и сформирован');assert.equal(read(A,'C6'),'Внесено');
    set(B,'N7','Выдан кредит');assert.equal(read(B,'Q7'),'Сверить версию');
    assert.equal(read(A,'C6'),'Внесено');
    set(A,'J6','Отменена');set(B,'N7','Нет');
    assert.equal(read(B,'Q7'),'План отменён');
    assert.equal(read(A,'C6'),'Внесено');
    set(B,'M7','Подтверждена');assert.equal(read(B,'Q7'),'План отменён');
    set(B,'M7','На проверке');set(A,'J6','В работе');
    set(A,'D6','B003');assert.equal(read(A,'C6'),'Нужна гостевая бронь');
    assert.equal(read(B,'C8'),'Гостевая задача');
    set(A,'F6','Уборка');assert.equal(read(A,'C6'),'Внесено');
    assert.equal(read(B,'C8'),'Внесено');
    set(A,'F6','План');set(A,'D6','B001');
    set(A,'O7',0);set(A,'D8','B003');
    assert.equal(read(A,'C8'),'Нужна гостевая бронь');
    assert.equal(read(B,'C8'),'Гостевая задача');
    set(A,'D8','B002');set(A,'O7',30);
    set(L,'D6','G999');assert.equal(read(A,'C6'),'Нужна гостевая бронь');
    assert.equal(read(B,'C6'),'Сверьте гостя');
    set(L,'D6','G001');
    set(B,'N7','Выдан кредит');assert.equal(read(start,'C9'),0);
    set(B,'N7','Нет');assert.equal(read(A,'C6'),'Внесено');
    assert.equal(read(B,'C8'),'Внесено');
    assert.equal(read(start,'C8'),1);
    console.log('CRM recalculation OK');
    return;
  }
  assert(['demo','template'].includes(mode));
  const {wb,rules}=build();
  wb.recalculate();
  console.error((await wb.inspect({kind:'table',range:'Сводка!B5:C10',include:'values,formulas',maxChars:700})).ndjson);
  console.error((await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME[?]|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:3},maxChars:320})).ndjson);
  const previews=[];
  for(const [sheetName,end] of Object.entries(bounds)){
    const range='A1:'+end+(sheetName===start?22:sheetName===ref?19:10);
    const image=await wb.render({sheetName,range,scale:1,format:'png'});
    previews.push(Buffer.from(await image.arrayBuffer()).toString('base64'));
  }
  const xlsx=await SpreadsheetFile.exportXlsx(wb);
  console.log(JSON.stringify({xlsx:Buffer.from(xlsx.data).toString('base64'),previews,bounds,rules,names}));
}
main().catch(err=>{console.error(err.stack?.slice(0,1000));process.exitCode=1});
