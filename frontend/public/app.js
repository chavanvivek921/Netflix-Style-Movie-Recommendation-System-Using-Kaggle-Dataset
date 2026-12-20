const $=s=>document.querySelector(s), esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const modal=$('dialog'), article=$('article'), size=24
let user, genres=[], view='Explore', offset=0, sequence=0, timer
async function api(path,body,method='POST'){
  const r=await fetch('/api/'+path,body?{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})
  if(r.status===401 && path==='auth/me')return null
  const data=await r.json()
  if(!r.ok)throw Error(Array.isArray(data.detail)?data.detail[0].msg:data.detail||'Request failed')
  return data
}
window.onunhandledrejection=e=>{
  const msg=String(e.reason.message)
  if(modal.open)$('#notice').textContent=msg
  else {$('#error').textContent=msg;setTimeout(()=>$('#error').textContent='',5000)}
}
function show(html){
  article.innerHTML=html+'<p id="notice" role="status"></p>'
  if(!modal.open)modal.showModal()
  modal.scrollTop=0
}
$('#close').onclick=()=>modal.close()
function account(register=false){
  const name='<input name="name" placeholder="Display name" required maxlength="80" value="'+esc(user?.name)+'">'
  show(user?'<h2>Preferences</h2><form>'+name+'Favorite genres'+
    genres.map(g=>'<label><input type="checkbox" name="genres" value="'+esc(g)+'" '+(user.genres.includes(g)?'checked':'')+'> '+esc(g)+'</label>').join('')+
    '<button class="primary">Save preferences</button></form><button id="switch">Sign out</button>':
    '<h2>'+(register?'Create an account':'Sign in')+'</h2><form>'+(register?name:'')+
    '<input name="email" type="email" required placeholder="Email"><input name="password" type="password" minlength="10" maxlength="128" required placeholder="Password (10+ characters)"><button class="primary">Continue</button></form><button id="switch">'+(register?'Sign in instead':'Create an account')+'</button>')
  $('#switch').onclick=async()=>{
    if(!user)return account(!register)
    await api('auth/logout',{});user=null;modal.close();browse('Explore')
  }
  $('form').onsubmit=async e=>{
    e.preventDefault()
    const f=new FormData(e.target)
    user=user?await api('auth/me',{name:f.get('name'),genres:f.getAll('genres')},'PUT'):
      await api(register?'auth/register':'auth/login',Object.fromEntries(f))
    modal.close();browse(view)
  }
}
$('#account').onclick=()=>account()
function poster(m){return m.poster?'<img loading="lazy" src="'+esc(m.poster)+'" alt="" onerror="this.remove()">':''}
function meta(m){return esc(m.year)+(m.rating?' · ★ '+m.rating+'/5':'')+(m.progress?' · '+m.progress+'%':'')}
function cards(rows){
  return rows.map(m=>'<button class="card" data-id="'+m.id+'"><div class="art" style="--h:'+m.id*47%360+'">'+esc(m.title)+poster(m)+'</div><b>'+esc(m.title)+'</b><span>'+meta(m)+'</span></button>').join('')
}
async function browse(next=view,more=false){
  if(next!=='Explore'&&!user)return account()
  view=next
  const seq=++sequence, explore=view==='Explore'
  $('#account').textContent=user?.name||'Sign in'
  document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===view))
  $('#heading').textContent=view
  for(const id of ['#search','#sort','#genre'])$(id).hidden=!explore
  $('#mode').hidden=view!=='For you'
  if(!more){offset=0;$('#results').replaceChildren();$('#feature').hidden=true}
  $('#more').hidden=true
  $('#status').textContent='Loading…'
  const params=new URLSearchParams({offset,limit:size})
  let path=view==='History'?'watch-history':view==='My list'?'watchlist':explore?'movies':'recommendations/'+user?.id
  if(explore)for(const k of ['sort','genre','search'])params.set(k==='search'?'q':k,$('#'+k).value)
  if(view==='For you')params.set('mode',$('#mode').value)
  const rows=await api(path+'?'+params)
  if(seq!==sequence)return
  if(explore&&!offset&&rows.length&&!$('#search').value){
    const m=rows[0]
    $('#feature').innerHTML=poster(m)+'<small>IN THE SPOTLIGHT</small><h1>'+esc(m.title)+'</h1>'+meta(m)+' · '+esc(m.duration)+'<p>'+esc(m.description)+'</p><button class="primary" data-id="'+m.id+'">View film →</button>'
    $('#feature').hidden=false
  }
  offset+=rows.length
  $('#results').insertAdjacentHTML('beforeend',cards(rows))
  $('#status').textContent=offset?'':explore?'No films match these filters.':'Nothing here yet. Explore a film to get started.'
  $('#more').hidden=rows.length<size
}
$('#more').onclick=()=>browse(view,true)
$('#search').oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>browse(),250)}
for(const id of ['#genre','#sort','#mode'])$(id).onchange=()=>browse()
let selected=0
async function detail(id){
  const token=++selected
  const [m,similar,a]=await Promise.all([api('movies/'+id),api('recommendations/similar/'+id+'?limit=6'),user?api('activity/'+id):null])
  if(token!==selected)return
  show('<h2>'+esc(m.title)+'</h2>'+meta(m)+' · '+esc(m.duration)+' · '+esc(m.maturity)+'<p>'+esc(m.genres.join(' · '))+'</p>'+esc(m.description)+'<p>'+esc([m.director,m.cast].filter(Boolean).join(' · '))+'</p>'+
    (a?'<div class="actions"><button id="save">'+(a.saved?'Remove from list':'+ My list')+'</button><button id="like">'+(a.liked===true?'✓ ':'')+'Like</button><button id="skip">'+(a.liked===false?'✓ ':'')+'Dislike</button></div>'+
    '<form id="rate"><label>Rating out of 5 <input type="number" min=".5" max="5" step=".5" required value="'+(a.score||'')+'"></label><textarea placeholder="Private review" maxlength="1500">'+esc(a.review)+'</textarea><button>Save rating</button></form>'+
    '<form id="progress"><label>Watched (%) <input required type="number" min="1" max="100" value="'+(a.progress||'')+'"></label><button>Save progress</button></form>':'<button id="signin">Sign in to save or rate</button>')+
    (similar.length?'<h3>Similar films</h3><div class="grid">'+cards(similar)+'</div>':''))
  if(!a){$('#signin').onclick=()=>account();return}
  async function save(path,body){
    await api(path,{movie_id:id,...body})
    if(token!==selected||!modal.open)return
    await detail(id);$('#notice').textContent='Saved'
    if(view!=='Explore')browse()
  }
  $('#save').onclick=()=>save('watchlist',{saved:!a.saved})
  $('#like').onclick=()=>save('recommendation-feedback',{liked:true})
  $('#skip').onclick=()=>save('recommendation-feedback',{liked:false})
  $('#rate').onsubmit=e=>{e.preventDefault();save('ratings',{score:+$('#rate input').value,review:$('textarea').value})}
  $('#progress').onsubmit=e=>{e.preventDefault();save('watch-history',{progress:+$('#progress input').value})}
}
document.addEventListener('click',e=>{
  const b=e.target.closest('button')
  if(b?.dataset.view)browse(b.dataset.view)
  if(b?.dataset.id)detail(+b.dataset.id)
})
async function start(){
  ;[user,genres]=await Promise.all([api('auth/me'),api('genres')])
  for(const g of genres)$('#genre').add(new Option(g,g))
  await browse()
}
start()
