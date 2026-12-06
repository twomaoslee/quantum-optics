(async function(){
 'use strict';
 const api=QOApi,$=id=>document.getElementById(id),params=new URLSearchParams(location.search);
 const room=params.get('room'),reasonRound=params.get('reasonRound');
 // The room code only ever lives in the QR link, so once the page is gone the student
 // has no way back except scanning again. Remember the last valid room so this page
 // itself becomes a bookmarkable entry point for the rest of the course.
 const roomKey='qo-classroom-last-room:v1',live={live:true},view=reasonRound?{reasonRound}:live;
 function savedRoom(){try{const value=localStorage.getItem(roomKey);return /^[A-F0-9]{12}$/.test(value||'')?value:null;}catch{return null;}}
 function rememberRoom(code){try{localStorage.setItem(roomKey,code);}catch{}}
 function showRoomSwitch(){if($('room-switch'))$('room-switch').hidden=false;}
 let state=null,roundId=null,polling=false,busy=false,reasonBusy=false,epoch=0,reasonKey='',reasonRevision='',studentNumber='';
 // Signatures of what is already in the DOM, so polls only rewrite what changed.
 let drawnQuestionId='',drawnOptionsKey='',drawnResultKey='';
 function setText(element,value){if(element&&element.textContent!==value)element.textContent=value;}
 function message(text){$('message').textContent=text||'';}
 function environment(){if(api.config.dev){$('environment').hidden=false;$('environment').textContent='本机联调 · 请使用虚拟姓名和学号。云端服务尚未接通。';}}
 environment();
 function controls(){
  const round=state?.round,open=round?.status==='open'&&api.now()<round.deadline;
  const selfCheck=round?.feedbackMode==='self-check',locked=selfCheck&&state?.own;
  $('choices').disabled=!open||busy||!!locked;
  $('submit').disabled=!open||busy||!!locked||!document.querySelector('input[name=choice]:checked');
  setText($('submit'),busy&&!reasonBusy?'正在提交…':locked?'答案已提交':state?.own?'更新答案':'提交答案');
  setText($('timer'),open?Math.max(0,Math.ceil((round.deadline-api.now())/1000))+' 秒':round?.revealed?'已结束':round?'0 秒':'—');
  setText($('state'),reasonRound&&round?'课堂第 '+round.number+' 次发题 · 补填理由':!round?'等待老师发题':open?selfCheck?'单轮自查 · 提交后可看解析':'第 '+round.number+' 轮 · 正在作答':round.revealed?'第 '+round.number+' 轮 · 已公布统计':selfCheck?'本轮自查已结束':'本轮已结束，等待老师公布');
  if($('reason-panel')&&state?.own){
   const pending=open&&!selfCheck&&document.querySelector('input[name=choice]:checked')?.value!==state.own.choice;
   $('reason-form').hidden=pending;$('reason-choices').disabled=busy;
   const comment=reasonComment(),selectedReason=selectedReasonId()||(comment?'other':null);
   $('save-reason').disabled=busy||!selectedReason;
   setText($('save-reason'),reasonBusy?'正在保存…':'保存原因与补充');
   $('clear-reason').hidden=!state.own.reason;$('clear-reason').disabled=busy;
   $('other-reason-text').disabled=busy;
   setText($('reason-hint'),pending?'请先更新答案，再为新答案补充原因。':'理由选填，不限时。可以选一项，也可以只写文字。老师换题后，仍可到「我的答题」补填。');
   setText($('reason-receipt'),pending?'':legacyReason()?'先前保存的原因：'+state.own.reason.text+'。原因选项已更新，可重新选择后保存。':selectedReason&&(selectedReason!==state.own.reason?.id||comment!==(state.own.reason?.comment||''))?'原因或补充尚未保存。':state.own.reason?'已保存原因与补充。':'');
  }
 }
 function selectedReasonId(){return document.querySelector('input[name=reason]:checked')?.value;}
 function reasonComment(){return ($('other-reason-text')?.value||'').normalize('NFKC').replace(/[\u0000-\u001f\u007f]/g,' ').trim();}
 function legacyReason(){return state?.own?.reason&&state.own.reasonOptionsVersion&&state.own.reason.version!==state.own.reasonOptionsVersion;}
 function draftKey(){return 'qo-reason-draft:'+studentNumber+':'+reasonRevision;}
 function readDraft(){try{return JSON.parse(sessionStorage.getItem(draftKey()));}catch{return null;}}
 function updateDraft(clear=false){
  try{
   if(clear)sessionStorage.removeItem(draftKey());
   else sessionStorage.setItem(draftKey(),JSON.stringify({id:selectedReasonId(),comment:$('other-reason-text').value}));
  }catch{}
 }
 function richText(element,text){
  element.replaceChildren();
  for(const part of text.split(/(\$[^$]+\$)/g)){
   if(part.startsWith('$')&&part.endsWith('$')&&window.katex){const span=document.createElement('span');katex.render(part.slice(1,-1),span,{throwOnError:false,trust:false});element.append(span);}
   else element.append(document.createTextNode(part));
  }
 }
 function drawReasons(next){
  if(!$('reason-panel'))return;
  const own=next.own,options=own?.reasonOptions||[];
  $('reason-panel').hidden=!own||!options.length;
  if(!own){reasonKey='';reasonRevision='';$('reason-choices').replaceChildren();$('reason-receipt').textContent='';if($('other-reason-text'))$('other-reason-text').value='';return;}
  $('reason-for').textContent='对应已提交答案 '+own.choice+' · 按你提交时的想法填写';
  const key=next.round.id+':'+own.choice+':'+(own.reasonOptionsVersion||''),revision=key+':'+(own.reason?.id||'')+':'+(own.reason?.submittedAt||'');
  if(key!==reasonKey){
   reasonKey=key;$('reason-choices').replaceChildren();
   const legend=document.createElement('legend');legend.className='sr-only';legend.textContent='选择一条主要原因';$('reason-choices').append(legend);
   for(const option of options){
    if(option.id==='unsure'){const hint=document.createElement('p');hint.className='fine reason-general';hint.textContent='不确定／其他情况';$('reason-choices').append(hint);}
    const label=document.createElement('label'),radio=document.createElement('input'),text=document.createElement('span');
    radio.type='radio';radio.name='reason';radio.value=option.id;richText(text,option.text);label.append(radio,text);$('reason-choices').append(label);
   }
  }
  if(revision!==reasonRevision){
   reasonRevision=revision;
   const draft=readDraft(),selected=draft?draft.id:legacyReason()?null:own.reason?.id;
   for(const radio of document.querySelectorAll('input[name=reason]'))radio.checked=radio.value===selected;
   $('other-reason-text').value=draft?draft.comment:own.reason?.comment||'';
  }
  $('reason-receipt').textContent=own.reason?'已保存选择原因。':'';
 }
 function showAnalysis(analysis){
  $('student-ai').hidden=!analysis;
  setText($('student-ai-text'),analysis?.status==='ready'?analysis.summary:analysis?.status==='failed'?'AI 小结暂未生成。':analysis?.status==='empty'?'本轮没有提交，暂无小结。':'正在等待全班 AI 小结…');
 }
 let requestedSummary='';
 async function requestSummary(next){
  const round=next.round;
  if(next.analysis?.status!=='idle'||!next.own||round?.feedbackMode!=='self-check'||requestedSummary===round.id)return;
  requestedSummary=round.id;
  try{
   const result=await api.call('student.summary',{questionId:next.question.id,roundId:round.id},next.code);
   if(state?.round?.id===round.id)showAnalysis(result.analysis);
  }catch(error){if(state?.round?.id===round.id&&error.code!=='HIDDEN')showAnalysis({status:'failed'});}
 }
 function historyLink(code){const url=new URL('history.html',location.href);url.search='';url.searchParams.set('room',code);$('my-answers').href=url.href;}
 function draw(next){
  const justPublished=next.round?.correct&&(!state?.round?.correct||state.round.id!==next.round.id);
  const previous=state;
  if(previous?.round?.id&&previous.round.id!==next.round?.id&&previous.round.feedbackMode==='self-check'&&previous.own){
   void requestSummary({...previous,analysis:{status:'idle'}});
  }
  state=next;historyLink(next.code);
  setText($('live-session'),next.title+(next.sessionType==='trial'?' · 试答':next.sessionType==='class'?' · 正式':'')+(next.createdAt?' · '+new Date(next.createdAt).toLocaleString('zh-CN'):''));
  $('student-ai-note').hidden=next.round?.feedbackMode!=='self-check';
  $('student-ai-label').textContent=next.round?.feedbackMode==='self-check'?'全班 AI 小结':'全班 AI 小结 · 综合各轮';
  // A question's body never changes for a given id, so rebuild it only when the
  // question changes. Previously every 5s poll re-ran KaTeX on the stem and every
  // formula line, roughly 1200 times per lecture on each student's phone.
  if(drawnQuestionId!==next.question.id){
   drawnQuestionId=next.question.id;
   const number=$('question-number');if(number)number.textContent=next.question.title.match(/^(?:思考题|课堂题)\s*\d+/)?.[0]||'当前题目';
   $('title').textContent=next.question.title;richText($('stem'),next.question.stem);
   const previousFigure=$('question-figure');if(previousFigure)previousFigure.remove();
   if(next.question.figure==='figures/l11-readlife.svg'||/^figures\/l12-q[1459]\.png$/.test(next.question.figure)){
    const graph=document.createElement('img');graph.id='question-figure';graph.alt=next.question.figureAlt||'激发态布居随时间的变化';graph.src=next.question.figure;graph.style.cssText='display:block;width:100%;max-width:38rem;margin:8px auto';$('stem').after(graph);
   }
   richText($('reference'),next.question.reference);$('math').replaceChildren();
   for(let math of next.question.mathLines||[next.question.math]){
    if(innerWidth<500)math=String.raw`\begin{gathered}`+math.replace(/,\s*\\(?:qquad|quad)\s*/g,String.raw`\\`)+String.raw`\end{gathered}`;
    const line=document.createElement('div');line.className='math-line';
    if(window.katex)katex.render(math,line,{throwOnError:false,displayMode:true,trust:false});
    else line.textContent=math;
    $('math').append(line);
   }
  }
  const optionsKey=(next.round?.id||'')+'|'+next.question.id;
  if(optionsKey!==drawnOptionsKey || !$('choices').children.length){
   drawnOptionsKey=optionsKey;roundId=next.round?.id;$('choices').replaceChildren();
   for(const [value,text] of next.question.options){
    const label=document.createElement('label'),radio=document.createElement('input'),span=document.createElement('span');
    radio.type='radio';radio.name='choice';radio.value=value;radio.checked=next.own?.choice===value;
    richText(span,value+'　'+text);label.append(radio,span);$('choices').append(label);
   }
  }
  const selfCheck=next.round?.feedbackMode==='self-check';
  setText($('receipt'),!reasonRound&&next.own?'已收到你的答案 '+next.own.choice+'。'+(next.round?.status==='open'?(selfCheck?'答案已锁定。':'截止前改选后请再次提交。'):'')+'理由选填，不限时。'+(typeof next.own.isCorrect!=='boolean'?'老师展示结果后，这里会显示对错和解析。':''):'');
  drawReasons(next);
  const result=$('result');result.hidden=!next.round?.revealed&&!next.round?.correct;
  const resultKey=[next.round?.id,next.round?.revealed,next.round?.correct,next.own?.choice,next.own?.isCorrect,next.round?.total,selfCheck?next.round.status:'',JSON.stringify(next.round?.counts||null)].join('|');
  if(resultKey!==drawnResultKey){
   drawnResultKey=resultKey;result.replaceChildren();
   if(next.round?.correct){
    const ownHeading=document.createElement('h2');ownHeading.textContent=next.own?(next.own.isCorrect?'你答对了':'这次答错了'):'本轮未作答';result.append(ownHeading);
    const selected=document.createElement('p');if(next.own){richText(selected,'你的选择：'+next.own.choice+'　'+next.question.options.find(([key])=>key===next.own.choice)?.[1]);result.append(selected);}
    const correct=document.createElement('p');richText(correct,'正确答案：'+next.round.correct+'　'+next.question.options.find(([key])=>key===next.round.correct)?.[1]);
    const explanation=document.createElement('p');richText(explanation,next.round.explanation);result.append(correct,explanation);
    if(next.own?.reasonOptions?.length){
     const reasonLink=document.createElement('a');reasonLink.href='#reason-panel';reasonLink.textContent='补填选择原因（可选）';
     reasonLink.addEventListener('click',event=>{event.preventDefault();$('reason-heading').focus({preventScroll:true});$('reason-panel').scrollIntoView({block:'start'});});result.append(reasonLink);
    }
   }
   if(next.round?.revealed){
    const heading=document.createElement('h2');heading.textContent='第 '+next.round.number+' 轮作答 · '+next.round.total+' 人';result.append(heading);
    for(const [letter] of next.question.options){const p=document.createElement('p');p.textContent=letter+'：'+next.round.counts[letter]+' 人';result.append(p);}
   }
  }
  showAnalysis(next.analysis);void requestSummary(next);
  controls();
  $('workspace').classList.add('ready');
  if(justPublished)result.scrollIntoView({block:'start'});
 }
 async function refresh(clearMessage=true){
  if(polling||busy||document.hidden||!api.stored())return;polling=true;
  const version=epoch;
  try{const next=await api.call('student.state',view,room);if(version===epoch){draw(next);if(clearMessage)message('');}}
  catch(e){message(e.message);if(e.code==='AUTH')showLogin();}
  finally{polling=false;}
 }
 function showLogin(){epoch++;document.body.classList.remove('answering');$('login').hidden=false;$('workspace').hidden=true;state=null;roundId=null;drawnQuestionId='';drawnOptionsKey='';drawnResultKey='';$('workspace').classList.remove('ready');$('choices').replaceChildren();$('receipt').textContent='';$('result').replaceChildren();drawReasons({own:null});}
async function enter(profile,firstState=null){
  studentNumber=profile.studentNumber;
  if(!reasonRound)rememberRoom(room);
  if(params.get('return')==='history'){const url=new URL('history.html',location.href);url.search='';url.searchParams.set('room',room);location.replace(url.href);return;}
  document.body.classList.add('answering');$('profile').textContent=profile.name+' · '+profile.studentNumber;$('login').hidden=true;$('workspace').hidden=false;
  // A returning student already carries a token, so me and student.state can be
  // fetched together instead of one after the other.
  if(firstState)draw(firstState);else await refresh();
}
 $('login-form').addEventListener('submit',async e=>{
  e.preventDefault();const button=e.submitter;button.disabled=true;message('');
  try{const data=Object.fromEntries(new FormData(e.target)),signed=await api.call('student.login',data,room);api.save(signed);await enter(signed.profile);}
  catch(error){message(error.message);}finally{button.disabled=false;}
 });
 $('choices').addEventListener('change',controls);
 $('answer-form').addEventListener('submit',async e=>{
  e.preventDefault();const choice=document.querySelector('input[name=choice]:checked')?.value;if(!choice||busy)return;
  busy=true;epoch++;controls();message('');
  try{
   const submittedTo=state.code,selfCheck=state.round.feedbackMode==='self-check';
   await api.call('student.submit',{choice,roundId},submittedTo);
   draw(await api.call('student.state',live,room));
   if(!selfCheck&&$('reason-panel')&&!$('reason-panel').hidden){$('reason-heading').focus({preventScroll:true});$('reason-panel').scrollIntoView({block:'start'});}
  }
  catch(error){message(error.message);}finally{busy=false;controls();await refresh(false);}
 });
 async function saveReason(reasonId){
  if(busy||!state?.own)return;
  busy=true;reasonBusy=true;epoch++;controls();message('');
  try{
   const comment=reasonId===null?'':reasonComment();
   await api.call('student.reason',{roundId,choice:state.own.choice,reasonId,comment},state.code);
   updateDraft(true);
   draw(await api.call('student.state',view,room));
   if(reasonId===null)$('reason-receipt').textContent='已清除原因，原答案保留。';
  }catch(error){message(error.message);}
  finally{busy=false;reasonBusy=false;controls();await refresh(false);}
 }
 if($('reason-form')){
  const reasonEdited=()=>{updateDraft();controls();};
  $('reason-choices').addEventListener('change',reasonEdited);
  $('reason-form').addEventListener('submit',event=>{event.preventDefault();const id=selectedReasonId()||(reasonComment()?'other':null);if(id)saveReason(id);});
  $('clear-reason').addEventListener('click',()=>saveReason(null));
  $('other-reason-text').addEventListener('input',reasonEdited);
 }
 $('logout').addEventListener('click',async()=>{try{await api.call('logout');api.save(null);showLogin();}catch(error){message(error.message);}});
 if(!room || !/^[A-F0-9]{12}$/.test(room)){
 const saved=savedRoom();
 if(saved){const url=new URL(location.href);url.searchParams.set('room',saved);location.replace(url.href);return;}
 message('请扫描老师课件上的课堂二维码进入。');$('login-form').hidden=true;return;
}
if(savedRoom()===room)showRoomSwitch();
const forget=$('forget-room');if(forget)forget.addEventListener('click',()=>{try{localStorage.removeItem(roomKey);}catch{}const url=new URL(location.href);url.search='';location.replace(url.href);});
if(/MicroMessenger/i.test(navigator.userAgent)&&$('wechat-hint'))$('wechat-hint').hidden=false;
// Start downloading the SDK and establishing the anonymous session now, while the
// student is still filling in name and number. Failure here is non-fatal, and the
// optional call keeps an older cached api.js from breaking the whole page.
api.warm?.();
 for(const [id,file]of [['live-link','student.html'],['my-answers','history.html']]){const url=new URL(file,location.href);url.search='';url.searchParams.set('room',room);$(id).href=url.href;}
 if(reasonRound){
  $('answer-form').hidden=true;
  document.querySelector('.time-remaining').hidden=true;
  document.querySelector('.question-head').setAttribute('aria-label','答题记录');
  $('live-link').removeAttribute('aria-current');
  $('my-answers').textContent='返回我的答题';
 }
 if(api.stored())try{const [me,first]=await Promise.all([api.call('me'),api.call('student.state',view,room)]);if(me.role==='student')await enter(me.profile,first);else api.save(null);}catch(error){message(error.message);}
 else try{const info=await api.call('room.public',live,room);$('lecture-name').textContent=info.title;}catch(error){message(error.message);showRoomSwitch();}
 setInterval(refresh,5000);setInterval(()=>{if(!document.hidden)controls();},250);
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});
})();
