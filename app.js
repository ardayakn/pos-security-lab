const form = document.querySelector('#analysis');
const input = document.querySelector('#payload');
const error = document.querySelector('#error');
const status = document.querySelector('#status');
let report;
function showError(message) {
  error.textContent = message;
  error.hidden = false;
  input.setAttribute('aria-invalid', 'true');
  error.focus();
}
input.addEventListener('input', () => { error.hidden = true; input.removeAttribute('aria-invalid'); });
document.querySelector('#file').addEventListener('change', async event => {
  const file = event.target.files[0];
  if (!file) return;
  if (file.size > 2000000) return showError('Dosya 2 MB sınırını aşıyor. Büyük girdiler için komut satırını kullanın.');
  try {
    const text = await file.text();
    if (file.name.endsWith('.jsonl')) {
      input.value = JSON.stringify({format: 'audit', events: text.trim().split('\n').map(line => JSON.parse(line))}, null, 2);
    } else input.value = text;
    input.dispatchEvent(new Event('input'));
    status.textContent = 'Dosya yüklendi. İncele düğmesiyle çalıştırın.';
  } catch { showError('Dosya okunamadı veya geçerli JSON içermiyor.'); }
});
document.querySelector('#example').addEventListener('click', async () => {
  try {
    const response = await fetch('/example');
    if (!response.ok) throw new Error();
    input.value = JSON.stringify(await response.json(), null, 2);
    input.dispatchEvent(new Event('input'));
  } catch { showError('Örnek veri alınamadı. Sunucunun çalıştığını kontrol edin.'); }
});
form.addEventListener('submit', async event => {
  event.preventDefault();
  let payload;
  try { payload = JSON.parse(input.value); } catch { return showError('Geçerli bir JSON girdisi yazın.'); }
  const button = form.querySelector('[type=submit]');
  button.disabled = true;
  status.textContent = 'İnceleme sürüyor…';
  try {
    const response = await fetch('/analyze', {method: 'POST', headers: {'Content-Type':'application/json', 'X-CSRF-Token': document.querySelector('[name=csrf-token]').content}, body: JSON.stringify(payload)});
    const value = await response.json();
    if (!response.ok) throw new Error(value.error || 'İnceleme başarısız.');
    report = value;
    status.textContent = value.message || 'İnceleme tamamlandı.';
    const metrics = document.querySelector('#metrics');
    metrics.replaceChildren();
    Object.entries(value.metrics || {}).forEach(([label, count]) => {
      const container = document.createElement('div'); container.className = 'metric';
      const number = document.createElement('strong'); number.textContent = String(count);
      const name = document.createElement('span'); name.textContent = label;
      container.append(number, name); metrics.append(container);
    });
    const findings = document.querySelector('#findings'); findings.replaceChildren();
    (value.findings || []).forEach(finding => {
      const item = document.createElement('div'); item.className = 'finding';
      const title = document.createElement('h3'); title.textContent = finding.title || finding.rule || finding.id || 'Bulgu';
      const detail = document.createElement('p'); detail.textContent = finding.description || JSON.stringify(finding);
      item.append(title, detail); findings.append(item);
    });
    document.querySelector('#raw').textContent = JSON.stringify(value, null, 2);
    document.querySelector('#results').hidden = false;
  } catch (failure) { showError(failure.message); status.textContent = 'Girdi veya bağlantı hatası.'; }
  finally { button.disabled = false; }
});
document.querySelector('#download').addEventListener('click', () => {
  if (!report) return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], {type:'application/json'}));
  const link = document.createElement('a'); link.href = url; link.download = 'security-report.json'; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
document.querySelector('#print').addEventListener('click', () => window.print());
