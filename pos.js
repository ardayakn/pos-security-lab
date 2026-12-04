let token;
const error = document.querySelector('#error');
const status = document.querySelector('#status');
function failure(message) { error.hidden = false; error.textContent = message; error.focus(); }
function resetSession() {
  token = undefined;
  document.querySelector('#workspace').hidden = true;
  document.querySelector('#login-panel').hidden = false;
  document.querySelector('#identity').textContent = 'Oturum kapalı';
}
async function request(path, body) {
  error.hidden = true;
  const response = await fetch(path, {method: body === undefined ? 'GET' : 'POST', headers: {'Content-Type':'application/json', ...(token ? {Authorization:`Bearer ${token}`} : {})}, ...(body === undefined ? {} : {body:JSON.stringify(body)})});
  const result = await response.json();
  if (response.status === 401) resetSession();
  if (!response.ok) throw new Error(result.error || 'İstek başarısız.');
  return result;
}
async function refresh() {
  const result = await request('/sales');
  const table = document.querySelector('#sales'); table.replaceChildren();
  for (const sale of result.sales) {
    const row = document.createElement('tr');
    for (const value of [sale.id, sale.amount_cents, sale.refunded_cents]) {
      const cell = document.createElement('td'); cell.textContent = String(value); row.append(cell);
    }
    table.append(row);
  }
}
for (const [id, path] of [['login','/auth/login'], ['sale','/sales'], ['refund','/refunds']]) {
  document.querySelector(`#${id}`).addEventListener('submit', async event => {
    event.preventDefault();
    const button = event.target.querySelector('[type=submit]'); button.disabled = true;
    const values = Object.fromEntries(new FormData(event.target));
    if ('amount_cents' in values) values.amount_cents = Number(values.amount_cents);
    try {
      const result = await request(path, values);
      if (id === 'login') {
        token = result.token;
        document.querySelector('#password').value = '';
        document.querySelector('#login-panel').hidden = true;
        document.querySelector('#workspace').hidden = false;
        document.querySelector('#identity').textContent = `${result.account} / ${result.tenant} / ${result.role}`;
      }
      status.textContent = id === 'refund' ? `İade sonucu: ${result.status}` : (id === 'sale' ? 'Satış kaydedildi.' : 'Oturum açıldı.');
      await refresh();
    } catch (problem) { failure(problem.message); }
    finally { button.disabled = false; }
  });
}
document.querySelector('#refresh').addEventListener('click', () => refresh().catch(problem => failure(problem.message)));
for (const [id, path] of [['export', '/export'], ['audit','/audit']]) {
  document.querySelector(`#${id}`).addEventListener('click', async () => {
    try {
      const result = await request(path);
      const url = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2)], {type:'application/json'}));
      const link = document.createElement('a'); link.href = url; link.download = `${id}.json`; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (problem) { failure(problem.message); }
  });
}
document.querySelector('#logout').addEventListener('click', async () => {
  try { await request('/auth/logout', {}); resetSession(); status.textContent = 'Oturum kapatıldı.'; }
  catch (problem) { failure(problem.message); }
});
