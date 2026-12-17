(() => {
  'use strict';
  const $ = sel => document.querySelector(sel);
  const all = sel => Array.from(document.querySelectorAll(sel));
  const emit = name => document.dispatchEvent(new Event('oma:' + name));
  const sayings = ['«Встретили как родных»', '«Самовар, чай с вареньем»', '«Обязательно вернемся в наш прекрасный домик»'];
  const labels = {spring:'Весна', summer:'Лето', autumn:'Осень', winter:'Зима'};
  const pictures = {
    summer:['С веранды видно, как по заливу идёт рябь. На столе чай, а впереди целый день без будильника.',3,'Вид на бухту с веранды',32,'Сирень в саду',7,'Яблоня у красной стены','Можно вместе с ребёнком посадить на грядке морковку, укроп или базилик.'],
    spring:['С крыши капает. Первую чашку хочется вынести на крыльцо, вторую уже выпить на веранде.',0,'Цветы у входа',13,'Деталь кухни',32,'Ветка сирени в саду','Вечером можно собраться у огня и послушать, как стихает ветер.'],
    autumn:['Пока все спят, можно поставить чайник и открыть банку варенья из ранеток. А можно поспать ещё.','apples','Ветка ранеток в саду',16,'Книги у окна',7,'Яблоки на ветке у дома','Если пойдёт дождь, над мангалом есть навес.'],
    winter:['За лесом светает. Во дворе так тихо, что слышно, как под ногами скрипит снег. А в доме уже закипает чайник.',1,'Новогодняя ёлка в гостиной',null,'Птица на заснеженной сосне',13,'Тарелки над кухонной мойкой','Если снег хорошо лепится, во дворе можно построить снеговика.']
  };
  const page=window.Oma={
    season:Object.hasOwn(labels,location.hash.slice(1))?location.hash.slice(1):'summer',plan:'',stay:{},embeds:content.embeds,
    setSeason(s){
      if(!Object.hasOwn(labels,s)||s===this.season)return;
      this.season=s; paint();emit('season');
    }
  };
  function paint(){
    const s=page.season, pic=pictures[s];
    document.documentElement.dataset.season=s;
    all('[data-scene]').forEach(p=>p.hidden=p.dataset.scene!==s);
    pressed('season-key',s);
    $('#season-story').textContent=pic[0];
    $('.credit').dataset.open={summer:'vista',autumn:'bay',winter:'winter-walk',spring:'credits'}[s];
    $('#credit-label').textContent={summer:'Вся панорама',autumn:'Вид из дома на залив',winter:'Видео зимнего двора',spring:'Ладога · Временное фото'}[s];
    $('#bay').open=$('#paaso').open=s==='autumn';
    $('#valaam').open=s==='summer';
    $('#winter-walk').open=s==='winter';
    for(const [selector,idx] of [['#morning-photo',1],['#cam-photo',3]]){
      const photo=$(selector);
      photo.src=content.photos[pic[idx]] ?? $('#camera-modal video').poster;
      photo.alt=pic[idx+1];
    }
    $('#yard-tip').textContent=pic[7]+' Во дворе есть качели, мангал и очаг. Дрова оплачиваются отдельно.';
  }
  function pressed(attr,value){
    for(const btn of all('[data-'+attr+']'))btn.setAttribute('aria-pressed',String(btn.getAttribute('data-'+attr)===value));
  }
  all('[data-season-key]').forEach(b=>b.onclick=()=>page.setSeason(b.dataset.seasonKey));
  paint();
  const film=$('.film video');
  film.poster=$('[data-scene=winter] img').src;
  for(const fold of all('#album details'))fold.ontoggle=()=>{
    if(!fold.open)fold.querySelectorAll('video').forEach(v=>v.pause());
  };
  for(const video of all('video')){
    video.onplay=()=>all('video').forEach(other=>{if(other!==video)other.pause()});
    const modal=video.closest('dialog');
    if(modal)modal.onclose=()=>video.pause();
  }
  all('[data-start]').forEach(button=>button.onclick=()=>{
    film.currentTime=Number(button.dataset.start);
    film.play().catch(error=>{
      if(error.name!=='AbortError')$('.film .note').textContent='Нажмите кнопку воспроизведения на видео.';
    });
  });
  $('#paaso-next').onclick=()=>{
    const [pine,valley]=all('#paaso img');
    const second=valley.hidden;
    pine.hidden=second;valley.hidden=!second;
    $('#paaso figcaption').textContent=second?'2 из 2 · Долина за ветками рябины':'1 из 2 · Вид на воду со скамейки у сосны';
    $('#paaso-next span').textContent=second?'Вернуться к виду на воду':'Посмотреть на долину';
  };
  // The trip follows confirmed form inputs. The panorama can still be explored independently.
  const data=content.ideas;
  let theme='family',mood='out',saved=null;
  const seasonForTrip=()=>page.stay.arrival?OmaRates.seasonOf(new Date(page.stay.arrival+'T12:00:00')):page.stay.period||page.season;
  function refreshExample(){
    const t=data.themes[theme],s=seasonForTrip();
    const [title,copy]=t[mood==='out'?s:mood];
    pressed('theme',theme);pressed('idea',mood);
    $('#plan-season').textContent=labels[s];
    $('#ages').hidden=theme!=='family';
    $('#idea-title').textContent=title;
    $('.woods').hidden=!(theme==='nature'&&['summer','autumn'].includes(s)&&mood==='out');
    $('#idea-copy').textContent=copy;
    $('#idea-source span').textContent=t.link[0];
    $('#idea-source').href=t.link[1];
    $('#idea-source').target=t.link[1].startsWith('#')?'_self':'_blank';
    $('#idea-source').rel='noopener';
    $('#ride-tip').textContent=data.arrival[$('#arrival').value][1];
    $('#meal-tip').textContent=t.meal;
    const kid=$('#age').value;
    $('#kid-tip').hidden=!kid||theme!=='family';
    $('#kid-tip').textContent=kid?data.children[kid][1]:'';
    $('#plan-note').textContent=theme==='family'&&!page.stay.children?
      'В примере учтём одного ребёнка. Состав гостей можно изменить перед запросом.':'Билеты, транспорт и столик вы бронируете сами.';
  }
  function syncPlan(){
    if(!saved)return;
    const t=data.themes[saved.theme];
    if(saved.theme==='family'&&!page.stay.children){saved=null;page.plan='';}
    else{
      const s=seasonForTrip();
      const idea=t[saved.mood==='out'?s:saved.mood][0];
      page.plan=[t.label,saved.kid&&data.children[saved.kid][0],data.arrival[saved.arrival][0],labels[s],idea].filter(Boolean).join(' · ');
    }
    emit('plan');
  }
  for(const name of ['season','stay'])document.addEventListener('oma:'+name,()=>{refreshExample();syncPlan()});
  all('[data-theme]').forEach(btn=>btn.onclick=()=>{theme=btn.dataset.theme;refreshExample()});
  all('[data-idea]').forEach(btn=>btn.onclick=()=>{mood=btn.dataset.idea;refreshExample()});
  $('#arrival').onchange=$('#age').onchange=refreshExample;
  $('#pick-idea').onclick=()=>{
    if(theme==='family'&&!page.stay.children){
      if(page.stay.adults>=content.house.maxGuests){
        $('#plan-note').textContent='Дом вмещает до '+content.house.maxGuests+' гостей. Проверьте состав гостей в календаре, чтобы добавить ребёнка.';
        return false;
      }
      page.includeChild();
    }
    $('#bk-plan input').checked=true;
    saved={theme,mood,arrival:$('#arrival').value,kid:theme==='family'?$('#age').value:''};
    syncPlan();
  };
  refreshExample();
  let idx=0;
  all('[data-quote]').forEach(b=>b.onclick=()=>{
    idx=(idx+Number(b.dataset.quote)+sayings.length)%sayings.length;
    $('#quote').textContent=sayings[idx];
  });
  const toggleNav=()=>$('.mast').classList.toggle('scrolled',window.scrollY>64);
  toggleNav();addEventListener('scroll',toggleNav,{passive:true});
  for(const opener of all('[data-open]')){
    opener.onclick=()=>{
      const modal=document.getElementById(opener.dataset.open);
      if(modal.matches('details')){
        modal.open=true;
        modal.querySelector('summary').focus({preventScroll:true});
        modal.scrollIntoView();
        return;
      }
      modal.showModal();
      // The visible player keeps its controls if the browser blocks playback.
      modal.querySelector('video')?.play().catch(()=>{});
      if(modal.id==='vista'){
        const view=modal.querySelector('.vista-scroll'),pic=view.querySelector('img');
        const center=()=>view.scrollLeft=(view.scrollWidth-view.clientWidth)*.46;
        if(pic.complete)center();else pic.onload=center;
        view.focus({preventScroll:true});
      }
    };
  }
  all('[data-close], .drawer a').forEach(el=>el.addEventListener('click',()=>el.closest('dialog').close()));
  function follow(){
    if(['#by-train','#moroznaya','#family-story','#bath-rules','#events','#paaso','#bay','#winter-walk','#valaam','#autumn-cat'].includes(location.hash))$(location.hash).open=true;
  }
  addEventListener('hashchange',follow);follow();
  all('a').forEach(a=>a.addEventListener('click',()=>{
    if(!a.getAttribute('href')?.startsWith('#'))return;
    const target=document.getElementById(a.hash.slice(1));
    if(target?.matches('details'))target.open=true;
  }));
})();
