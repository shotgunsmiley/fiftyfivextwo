'use strict';
const login = document.getElementById('login'), grant = document.getElementById('grant');
const statusLine = document.getElementById('status');
let token = '', pending = null;
async function post(path, body) {
  const headers = {'Content-Type':'application/json'};
  if (token) headers.Authorization = 'Bearer ' + token;
  const r = await fetch(path, {method:'POST', headers, body:JSON.stringify(body), cache:'no-store'});
  const out = await r.json();
  if (!r.ok || !out.ok) throw Object.assign(new Error(out.message || 'Request failed.'), {retry:r.status >= 500});
  return out;
}
login.addEventListener('submit', async e => {
  e.preventDefault();
  const button = login.querySelector('button');
  button.disabled = true;
  try {
    const reply = await post('/auth/login', Object.fromEntries(new FormData(login)));
    const me = await fetch('/me', {headers:{Authorization:'Bearer '+reply.token}, cache:'no-store'}).then(r=>r.json());
    if (!me.owner_tools) throw new Error('This account is not enrolled for owner tools.');
    token = reply.token; login.reset(); login.hidden = true; grant.hidden = false;
    statusLine.textContent = 'Signed in. Close this tab when done.';
  } catch (err) {statusLine.textContent = err.message;}
  finally {login.elements.namedItem('password').value = ''; button.disabled = false;}
});
grant.elements.mode.addEventListener('change', () => {
  const giving = grant.elements.mode.value === 'give';
  document.getElementById('recipient').hidden = !giving;
  grant.elements.namedItem('username').required = giving;
});
grant.addEventListener('submit', async e => {
  e.preventDefault();
  const button = grant.querySelector('button');
  if (!pending) {
    const body = Object.fromEntries(new FormData(grant));
    body.amount = Number(body.amount);
    const summary = body.mode === 'create' ? 'Create for yourself' : 'Give to ' + body.username;
    if (!confirm(summary + ': ' + body.amount + ' Emblems?')) return;
    body.action_id = crypto.randomUUID(); pending = body;
    for (const input of grant.querySelectorAll('input, select')) input.disabled = true;
  }
  button.disabled = true;
  try {
    const out = await post('/owner/emblems', pending);
    statusLine.textContent = out.amount + ' Emblems granted to ' + out.username + '. Your balance: ' + out.owner_balance + '.';
    pending = null; grant.elements.amount.value = ''; grant.elements.reason.value = '';
  } catch (err) {
    if (err.retry === false) pending = null;
    statusLine.textContent = err.message + (pending ? ' Tap Retry to check the same action.' : '');
  } finally {
    button.textContent = pending ? 'Retry the same action' : 'Review and submit';
    if (!pending) for (const input of grant.querySelectorAll('input, select')) input.disabled = false;
    button.disabled = false;
  }
});
