// Qraya front end: plain JS, talks to the FastAPI backend under /api.
const $ = (id) => document.getElementById(id);
let current = null; // the selected course

async function api(path, options = {}) {
  const res = await fetch('/api' + path, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Error ${res.status}`);
  return data;
}
const postJSON = (path, body) =>
  api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });

function el(tag, className, text) {
  const e = document.createElement(tag);
  if (className) e.className = className;
  if (text !== undefined) e.textContent = text; // textContent = no HTML injection from model output
  return e;
}

// ---------- courses ----------
async function loadCourses(selectId) {
  const list = await api('/courses');
  const ul = $('courses');
  ul.replaceChildren();
  for (const c of list) {
    const li = el('li');
    li.dataset.id = c.id;
    li.append(el('span', 'name', c.name));
    const del = el('button', 'del', '✕');
    del.title = 'Delete course';
    del.onclick = async (e) => {
      e.stopPropagation();
      if (!confirm(`Delete "${c.name}"?`)) return;
      await api(`/courses/${c.id}`, { method: 'DELETE' });
      if (current && current.id === c.id) select(null);
      loadCourses();
    };
    li.append(del);
    li.onclick = () => select(c);
    ul.append(li);
  }
  if (selectId) select(list.find((c) => c.id === selectId) || null);
  else if (!current && list.length) select(list[0]);
}

function select(course) {
  current = course;
  document.querySelectorAll('#courses li').forEach((li) =>
    li.classList.toggle('active', course && +li.dataset.id === course.id));
  $('empty').hidden = !!course;
  $('workspace').hidden = !course;
  if (!course) return;
  $('course-name').textContent = course.name;
  $('course-meta').textContent = `${course.pages} pages · ${course.chunks} chunks`;
  $('chat').replaceChildren();
  $('summary').textContent = '';
  $('quiz').replaceChildren();
}

async function upload(file) {
  const status = $('upload-status');
  status.className = 'status';
  if (!file || !file.name.toLowerCase().endsWith('.pdf')) {
    status.textContent = 'Please choose a PDF.';
    status.classList.add('error');
    return;
  }
  status.innerHTML = '';
  status.append(el('span', 'thinking', `Reading & indexing ${file.name}`));
  const form = new FormData();
  form.append('file', file);
  try {
    const c = await api('/courses', { method: 'POST', body: form });
    status.textContent = `Added: ${c.pages} pages, ${c.chunks} chunks.`;
    await loadCourses(c.id);
  } catch (err) {
    status.textContent = err.message;
    status.classList.add('error');
  }
}

$('file').onchange = (e) => { upload(e.target.files[0]); e.target.value = ''; };
const drop = $('drop');
['dragenter', 'dragover'].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add('over'); }));
['dragleave', 'drop'].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove('over'); }));
drop.addEventListener('drop', (e) => upload(e.dataTransfer.files[0]));

// ---------- tabs ----------
document.querySelectorAll('.tab').forEach((tab) => {
  tab.onclick = () => {
    document.querySelectorAll('.tab').forEach((t) => t.classList.toggle('active', t === tab));
    for (const name of ['ask', 'summary', 'quiz']) $(`panel-${name}`).hidden = tab.dataset.tab !== name;
  };
});

// ---------- ask ----------
$('ask-form').onsubmit = async (e) => {
  e.preventDefault();
  const q = $('question').value.trim();
  if (!q || !current) return;
  const chat = $('chat');
  chat.append(el('div', 'msg user', q));
  const bot = el('div', 'msg bot');
  bot.append(el('span', 'thinking', 'Searching the course'));
  chat.append(bot);
  $('question').value = '';
  const btn = e.submitter; btn.disabled = true;
  try {
    const r = await postJSON(`/courses/${current.id}/ask`, { question: q });
    bot.replaceChildren(document.createTextNode(r.answer));
    if (r.sources.length) {
      const s = el('div', 'sources');
      for (const src of r.sources) {
        const chip = el('span', 'chip', `p. ${src.page}`);
        chip.title = src.snippet + '…';
        s.append(chip);
      }
      bot.append(s);
    }
  } catch (err) {
    bot.className = 'msg bot error';
    bot.textContent = err.message;
  } finally {
    btn.disabled = false;
    bot.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
};

// ---------- summary ----------
$('summary-btn').onclick = async (e) => {
  if (!current) return;
  const out = $('summary');
  out.replaceChildren(el('span', 'thinking', 'Summarizing'));
  e.target.disabled = true;
  try {
    const r = await postJSON(`/courses/${current.id}/summary`);
    out.textContent = r.summary;
  } catch (err) {
    out.textContent = err.message;
  } finally {
    e.target.disabled = false;
  }
};

// ---------- quiz ----------
$('quiz-form').onsubmit = async (e) => {
  e.preventDefault();
  if (!current) return;
  const box = $('quiz');
  box.replaceChildren(el('span', 'thinking', 'Writing questions'));
  const btn = e.submitter; btn.disabled = true;
  try {
    const r = await postJSON(`/courses/${current.id}/quiz`, {
      count: +$('quiz-count').value,
      topic: $('quiz-topic').value.trim(),
    });
    renderQuiz(r.questions);
  } catch (err) {
    box.replaceChildren(el('p', 'status error', err.message));
  } finally {
    btn.disabled = false;
  }
};

function renderQuiz(questions) {
  const box = $('quiz');
  box.replaceChildren();
  let answered = 0, correct = 0;
  const score = el('p', 'score', `0 / ${questions.length}`);
  questions.forEach((q, i) => {
    const card = el('div', 'q');
    card.append(el('h3', null, `${i + 1}. ${q.question}`));
    const choices = el('div', 'choices');
    q.choices.forEach((text, j) => {
      const b = el('button', 'choice', text);
      b.type = 'button';
      b.onclick = () => {
        choices.querySelectorAll('button').forEach((x, k) => {
          x.disabled = true;
          if (k === q.answer) x.classList.add('right');
        });
        if (j !== q.answer) b.classList.add('wrong'); else correct++;
        answered++;
        const page = q.page ? ` (p. ${q.page})` : '';
        if (q.explanation || page) card.append(el('p', 'explain', q.explanation + page));
        score.textContent = `${correct} / ${questions.length}` + (answered === questions.length ? ' · done!' : '');
      };
      choices.append(b);
    });
    card.append(choices);
    box.append(card);
  });
  box.append(score);
}

// ---------- start ----------
api('/health')
  .then((h) => { $('health').textContent = `Model: ${h.chat} · Embeddings: ${h.embeddings}`; })
  .catch(() => { $('health').textContent = 'Backend not reachable'; });
loadCourses();
