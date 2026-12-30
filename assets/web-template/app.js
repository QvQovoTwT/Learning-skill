(() => {
  'use strict';
  const $ = selector => document.querySelector(selector);
  const {title, courses, markup = {}} = JSON.parse($('#course-data').textContent);
  // Only compiled course text may use this map. All personal input goes through esc.
  const prose = value => Object.hasOwn(markup, value) ? markup[value] : esc(value).replace(/\n/g, '<br>');
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c =>
    ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[c]);
  const pad = n => String(n).padStart(2, '0');
  const date = () => {
    const d = new Date();
    return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}`;
  };
  const priorities = {core:'核心掌握', normal:'建议掌握', extra:'按需了解'};
  const modes = {system:'系统复习', exam:'考前复习', quick:'快速复习',
    systematic:'系统学习', diagnostic:'诊断补弱', sprint:'考前速记',
    'milestone-driven':'项目推进', 'comparative-synthesis':'对比综合'};
  const origins = {original:'自编题', excerpt:'原题节选', adapted:'改编题'};
  const types = {single:'单选', multiple:'多选', short:'简答'};
  const screens = {home:'复习首页', chapter:'章节自测', wrong:'错题回顾', saved:'收藏题目',
                   notes:'笔记与日期', quick:'考前速查', sources:'来源与覆盖'};
  const lookup = (list, id) => list.find(x => x.id === id);
  let course, state, section, current;
  let toastTimer;
  function notify(message) {
    clearTimeout(toastTimer);
    $('#toast').textContent = message;
    $('#toast').classList.add('show');
    toastTimer = setTimeout(() => $('#toast').classList.remove('show'), 3000);
  }

  // Store only study records. The course content and answer key live in the HTML.
  // Keep the original key so existing lesson history survives the project rename.
  const storageKey = c => 'course-review:v1:' + c.id;
  const blankTopic = () => ({note:'', done:false, dates:[]});
  const blankQuestion = () => ({selected:[], text:'', favorite:false, wrong:false,
    submitted:false, hint:0, checks:[], grade:null});
  const ensure = condition => { if (!condition) throw Error('复习记录格式不符'); };
  const record = value => value && typeof value === 'object' && !Array.isArray(value);
  const indices = (v, n) => Array.isArray(v) && new Set(v).size === v.length &&
    v.every(i => Number.isInteger(i) && i >= 0 && i < n);
  function restore(c, input = {topics:{}, questions:{}}) {
    ensure(record(input) && record(input.topics) && record(input.questions));
    const result = {topics:Object.create(null), questions:Object.create(null), attempts:[]};
    if (input.attempts) {
      ensure(Array.isArray(input.attempts));
      for (const log of input.attempts) {
        ensure(record(log) && typeof log.id === 'string' && typeof log.unitId === 'string' &&
          typeof log.challengeId === 'string' && Number.isSafeInteger(log.at) &&
          (log.elapsedMs === null || Number.isSafeInteger(log.elapsedMs)) &&
          [null,true,false].includes(log.correct) && [null,1,2,3].includes(log.level) && Array.isArray(log.errorTags) &&
          log.errorTags.every(t => typeof t === 'string'));
        result.attempts.push({id:log.id, courseId:c.id, unitId:log.unitId, challengeId:log.challengeId,
          at:log.at, elapsedMs:log.elapsedMs, hintUsed:log.hintUsed === true, answerViewed:log.answerViewed === true,
          correct:log.correct, level:log.level, errorTags:log.errorTags});
      }
    }
    for (const t of c.topics) {
      const item = Object.hasOwn(input.topics, t.id) ? input.topics[t.id] : blankTopic();
      ensure(record(item) && typeof item.note === 'string' && typeof item.done === 'boolean' &&
        Array.isArray(item.dates) && item.dates.every(v => typeof v === 'string' &&
          /^\d{4}-\d{2}-\d{2}$/.test(v) && Number.isFinite(Date.parse(v))));
      result.topics[t.id] = {note:item.note, done:item.done, dates:[...new Set(item.dates)].sort()};
    }
    for (const q of c.questions) {
      const a = Object.hasOwn(input.questions, q.id) ? input.questions[q.id] : blankQuestion();
      ensure(record(a) && typeof a.text === 'string' &&
        ['favorite','wrong','submitted'].every(k => typeof a[k] === 'boolean') &&
        [true,false,null].includes(a.grade) && Number.isInteger(a.hint) && a.hint >= 0 &&
        indices(a.selected, q.options?.length || 0) && (q.type !== 'single' || a.selected.length <= 1));
      const saved = blankQuestion();
      for (const k of Object.keys(saved)) saved[k] = a[k];
      if (typeof a.attemptId === 'string') saved.attemptId = a.attemptId;
      saved.hint = Math.min(a.hint, q.hints.length);
      ensure(Array.isArray(a.checks) && a.checks.every(i => Number.isInteger(i) && i >= 0));
      saved.checks = [...new Set(a.checks)].filter(i => i < (q.rubric?.length || 0));
      result.questions[q.id] = saved;
    }
    return result;
  }
  const memory = new Map();
  const blocked = new Set();
  function storageWarning() {
    $('#save-state').textContent = '无法读写本机记录，请及时导出';
    $('#save-state').classList.add('warning');
  }
  for (const c of courses) {
    try {
      const raw = localStorage.getItem(storageKey(c));
      memory.set(c.id, restore(c, raw === null ? undefined : JSON.parse(raw)));
    } catch {
      memory.set(c.id, restore(c));
      blocked.add(c.id);
      storageWarning();
    }
  }
  function persist(c) {
    if (blocked.has(c.id)) return;
    try { localStorage.setItem(storageKey(c), JSON.stringify(memory.get(c.id))); }
    catch { storageWarning(); }
  }
  function activity(id) {
    const dates = state.topics[id].dates;
    if (!dates.includes(date())) dates.push(date());
    $('#clock').textContent = date();
    persist(course);
  }
  function download(name, body, type='application/json') {
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([body], {type}));
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  }
  function exportFile() {
    download(`learning-skill-${date()}.json`, JSON.stringify({version:1, courses:Object.fromEntries(memory)}));
  }
  function exportFeedback() {
    const includeNotes = $('#feedback-notes').checked;
    const attempts = state.attempts.map(row => ({...row,
      favorite:!!state.questions[row.challengeId]?.favorite,
      ...(includeNotes ? {note:state.topics[row.unitId]?.note || ''} : {})}));
    const favorites = course.questions.filter(q => state.questions[q.id].favorite).map(q => q.id);
    download('feedback-log.json', JSON.stringify({schemaVersion:2,courseId:course.id,attempts,favorites},null,2));
    $('#feedback-notes').checked = false;
  }
  const timers = new Map();
  function begin(q) {
    if (!timers.has(q)) timers.set(q, performance.now());
  }
  function logAttempt(q, a) {
    const started = timers.get(q);
    timers.delete(q);
    a.attemptId = crypto.randomUUID?.() || Date.now()+'-'+Math.random();
    state.attempts.push({id:a.attemptId,courseId:course.id,unitId:q.topic,challengeId:q.id,
      at:Date.now(),elapsedMs:started===undefined ? null : Math.round(performance.now()-started),
      hintUsed:a.hint>0,answerViewed:false,correct:a.grade,errorTags:[],
      level:a.grade===null ? null : !a.grade ? 1 : a.hint ? 2 : 3});
  }
  $('#import-file').addEventListener('change', async e => {
    const file = e.target.files[0];
    e.target.value = '';
    if (!file) return;
    try {
      const data = JSON.parse(await file.text());
      ensure(data?.version === 1 && record(data.courses));
      const matched = courses.filter(c => Object.hasOwn(data.courses, c.id));
      if (!matched.length) return notify('未找到当前课程的记录');
      // Validate every record before replacing any course. Keep new topics missing in old exports.
      const incoming = matched.map(c => {
        const previous = memory.get(c.id);
        const item = data.courses[c.id];
        ensure(record(item) && record(item.topics) && record(item.questions));
        ensure(!item.attempts || Array.isArray(item.attempts));
        const merged = {topics:{...previous.topics,...item.topics},
                        questions:{...previous.questions,...item.questions},
                        attempts:[...new Map([...previous.attempts,...(item.attempts || [])].map(x=>[x.id,x])).values()]};
        return [c, restore(c, merged)];
      });
      if (!confirm('将用导入的记录覆盖同名条目。涉及课程为 ' + matched.map(c => c.title).join('、') + '。继续吗？')) return;
      for (const [c, data] of incoming) {
        memory.set(c.id, data);
        persist(c);
      }
      render();
      notify('复习记录已恢复');
    } catch { notify('导入失败，请使用本站导出的 JSON 进度文件'); }
  });

  const addr = (path, c = course) => '#' + c.id + '/' + path;
  const topicLink = (t, c = course) => addr('topic/' + t.id, c);
  const badge = t => `<span class="priority ${t.priority}">${priorities[t.priority]}</span>`;
  const sequence = texts => `<ol class="steps">${texts.map(v => `<li>${prose(v)}</li>`).join('')}</ol>`;
  const chapters = () => [...new Set(course.topics.map(t => t.chapter))];
  const hasTests = () => !course.archetype || course.questions.some(q => q.stage === 'chapter');
  const selectedQuestions = name => course.questions.filter(q =>
    name === 'wrong' ? state.questions[q.id].wrong : state.questions[q.id].favorite);
  const action = (key, text, style='secondary') =>
    `<button class="btn ${style}" type="button" data-action="${key}">${esc(text)}</button>`;
  function nav() {
    const navLink = (path, text, meta = '') => {
      const active = path === (current ? 'topic/' + current.id : section);
      return `<a class="nav-topic${active ? ' active' : ''}" href="${addr(path)}" ${active ? 'aria-current="page"' : ''}>${esc(text)}<b>${esc(meta)}</b></a>`;
    };
    $('#course-switcher').innerHTML = courses.length < 2 ? '' : courses.map(c =>
      `<a href="${addr('home', c)}" class="${c === course ? 'active' : ''}">${esc(courses.some(other => other!==c && other.subject===c.subject) ? c.title : c.subject)}</a>`).join('');
    const ordered = course.archetype ? course.topics :
      chapters().flatMap(ch => course.topics.filter(t => t.chapter === ch));
    $('#topic-nav').innerHTML = Object.entries(screens)
      .filter(([id]) => id !== 'chapter' || hasTests())
      .map(([id, label]) => navLink(id, label,
        ['wrong','saved'].includes(id) ? selectedQuestions(id).length : '')).join('') +
      ordered.map((t,i) => (t.chapter === ordered[i-1]?.chapter ? '' :
        `<div class="nav-chapter">${esc(t.chapter)}</div>`) + navLink('topic/' + t.id, t.title,
          state.topics[t.id].done ? '✓' : t.priority === 'core' ? '核心' : '')).join('');
  }
  function pageHeading(name, lead = '') {
    return `<div class="hero"><div><div class="eyebrow">${esc(course.subject)}　/　${modes[course.mode]}</div>
      <h1 class="title">${esc(name)}</h1>${lead ? `<div class="lead">${esc(lead)}</div>` : ''}</div></div>`;
  }
  function overview() {
    const rank = Object.keys(priorities);
    const list = course.archetype ? course.topics : course.topics.slice().sort((a,b) => rank.indexOf(a.priority)-rank.indexOf(b.priority));
    const next = list.find(t => !state.topics[t.id].done);
    const done = list.filter(t => state.topics[t.id].done).length;
    const completed = course.questions.filter(q => state.questions[q.id].grade !== null).length;
    return pageHeading(course.title, course.overview) +
      `<div class="layout">
        <div><h2>优先复习清单</h2>
          <div class="search-results">${list.map((t,i) => `
          <a href="${topicLink(t)}" class="result priority-row">
            <span class="index">${pad(i+1)}</span>
            <div><div class="topic-meta"><b>${esc(t.title)}</b>${badge(t)}
              ${state.topics[t.id].done ? '<small>已掌握 ✓</small>' : ''}</div>
              <small>${esc(t.reason)}</small></div><span class="arrow">↗</span>
          </a>`).join('')}</div></div>
        <aside class="side-card">
          <h3>复习进度</h3><div class="counter"><b>${done}</b> / ${list.length} 个知识点已掌握</div>
          <div class="progress"><i style="width:${100*done/list.length}%"></i></div>
          <p class="muted">${chapters().length} 章　·　已评 ${completed} / ${course.questions.length} 题</p>
          <a class="btn" href="${next ? topicLink(next) : addr(hasTests() ? 'chapter' : 'quick')}">${next ? (done || state.topics[next.id].dates.length ? '继续学习' : '开始学习') : hasTests() ? '进入章节自测' : '复习要点'} →</a>
          <div class="section"><h3>复习范围</h3><div class="muted">${esc(course.scope)}</div></div>
          <a href="${addr('sources')}">查看资料与覆盖情况 ↗</a>
        </aside>
      </div>`;
  }

  function source(s, ref) {
    let url = '';
    if (s.kind === 'web' && /^https?:\/\//i.test(s.url)) url = s.url;
    if (s.kind === 'local' && s.href && !/^(\/|[a-z]+:)|[\\\s]/i.test(s.href)) url = s.href;
    const page = ref?.location.match(/(?:PDF\s*第?\s*|^第\s*|^p(?:age)?\.?\s*)(\d+)/i);
    if (page && /\.pdf$/i.test(url)) url += '#page=' + page[1];
    const line = ref?.location.match(/(?:^L|第\s*)(\d+)(?:\s*[-–—]\s*L?\d+)?\s*(?:行|$)/);
    if (line && /\.(py|rs|js|ts|c|cpp|h|java|go|sql)$/i.test(url)) url += '#L' + line[1];
    const label = esc(s.title) + (ref ? ' · ' + esc(ref.location) : '');
    const meta = [s.edition, s.path, s.accessed && '访问于 ' + s.accessed,
      s.kind === 'original' && '自编资料', ref?.note].filter(Boolean);
    return `<div class="reference">
      ${url ? `<a target="_blank" rel="noopener noreferrer" href="${esc(url)}">${label} ↗</a>` : `<strong>${label}</strong>`}
      <small>${meta.map(esc).join(' · ')}</small></div>`;
  }
  const reference = ref => source(lookup(course.sources, ref.source), ref);
  function related(link) {
    const c = link.course ? lookup(courses, link.course) : course;
    if (!c) return `<small>${esc(link.label)}（另见课程 ${esc(link.course)}）</small>`;
    const dest = lookup(c.topics, link.topic);
    return `<a href="${topicLink(dest,c)}">${esc(link.label)}<br><b>${c === course ? '' : esc(c.subject) + ' / '}${esc(dest.title)} ↗</b></a>`;
  }
  function lesson(t) {
    const progress = state.topics[t.id];
    const quiz = course.questions.filter(q => q.topic === t.id && q.stage === 'topic');
    const next = course.topics[course.topics.indexOf(t)+1];
    const emptyEnd = !next && !hasTests();
    const sections = [...(t.blocks ? [['theory','要点与实践']] : [['theory','原理与推导'], ['example','例题拆解']]), ['errors','容易出错的地方'],
      ['refs','原始资料'], ...(quiz.length ? [['practice','随堂自测']] : []), ['personal','我的笔记']];
    const teaching = t.blocks ? `<section id="theory">${t.blocks.map(b=>`
        <details class="section" open><summary>${esc(b.label)}</summary>
        <div>${prose(b.text)}</div></details>`).join('')}
        ${Object.entries(t.starterFiles).map(([name,body],i)=>`<details class="section">
        <summary>练习文件 · ${esc(name)}</summary><pre class="study-code">${esc(body)}</pre>
        <button class="btn secondary" data-starter="${i}">下载练习文件</button></details>`).join('')}</section>` :
        `<details class="section" id="theory" open><summary>原理与推导</summary>
          <p>${prose(t.explanation)}</p>${t.steps.length ? sequence(t.steps) : ''}</details>
        <details class="section" id="example" open><summary>例题拆解</summary>
          <div class="example"><div class="prompt">${prose(t.example.prompt)}</div>
          ${sequence(t.example.steps)}<b>${prose(t.example.answer)}</b></div></details>`;
    return `<div class="layout">
      <article class="content-card">
        <div class="topic-meta">${badge(t)}<small>${esc(t.chapter)}</small></div>
        <h1 class="topic-title">${esc(t.title)}</h1>
        <div class="lead">${prose(t.intro)}</div>
        <div class="why"><b>为什么要学</b><br>${prose(t.why)}</div>
        ${teaching}
        <details class="section" id="errors" open><summary>容易出错的地方</summary>
          <ul class="steps pitfall">${t.pitfalls.map(v => `<li>${prose(v)}</li>`).join('')}</ul></details>
        <details class="section" id="refs" open><summary>原始资料</summary>${t.refs.map(reference).join('')}</details>
        ${quiz.length ? `<section class="section" id="practice"><h2>随堂自测 · ${quiz.length}</h2>${quiz.map(question).join('')}</section>` : ''}
        <section class="section" id="personal"><h2><label for="note">我的笔记</label></h2>
          <textarea id="note" class="note" placeholder="用自己的话写下关键条件或错因">${esc(progress.note)}</textarea>
          <div class="finish">${action('done', progress.done ? '已掌握 ✓ · 撤销' : '标为已掌握','')}
          <a href="${emptyEnd ? addr('quick') : next && (course.archetype || next.chapter === t.chapter) ? topicLink(next) : addr('chapter/' + t.id)}">
            ${emptyEnd ? '复习要点' : next && (course.archetype || next.chapter === t.chapter) ? '下一节 · ' + esc(next.title) : '进入章节自测'} →</a></div></section>
      </article>
      <aside class="side-card">
        <h3>本节目录</h3>
        ${sections.map(([id,label]) => `<button class="jump text-button" data-jump="${id}">${label}</button>`).join('')}
        ${t.reason !== t.why ? `<div class="section"><h3>重点依据</h3><div class="muted">${esc(t.reason)}</div></div>` : ''}
        ${t.related.length ? `<div class="section"><h3>关联知识</h3>${t.related.map(related).join('')}</div>` : ''}
      </aside>
    </div>`;
  }

  const letter = i => i < 26 ? String.fromCharCode(65+i) : String(i+1);
  function answer(q, a) {
    const short = q.type === 'short';
    const attempt = state.attempts.find(row => row.id === a.attemptId && row.challengeId === q.id);
    const tags = ['概念混淆','边界遗漏','计算失误','语法或接口','证据不足','其他'];
    const result = a.grade === null ? '请对照评分要点自评' : a.grade ? '回答正确' : '需巩固 · 已加入错题';
    return `<div class="answer-box" role="status"><strong>${result}</strong>
      <details open><summary>参考答案与解析</summary>
        <b>${short ? prose(q.answer) : q.answer.map(letter).join('、')}</b>
        <p>${prose(q.explanation)}</p>
        ${short ? `<div class="rubric">${q.rubric.map((v,i) =>
          `<label><input type="checkbox" data-check="${i}" ${a.checks.includes(i) ? 'checked' : ''}>${prose(v)}</label>`).join('')}
          ${action('self', '按勾选要点自评')}</div>` : ''}
        ${attempt ? `<div class="rubric">本次错因（选填）${tags.map(tag=>`<label>
          <input type="checkbox" data-error="${tag}" ${attempt.errorTags.includes(tag)?'checked':''}>${tag}</label>`).join('')}</div>` : ''}
      </details></div>`;
  }
  function question(q, i) {
    const a = state.questions[q.id];
    const t = lookup(course.topics,q.topic);
    const controls = q.type === 'short' ?
      `<textarea class="short-input" aria-label="第 ${i+1} 题作答" placeholder="先写出你的思路，再对照评分要点" ${a.submitted ? 'readonly' : ''}>${esc(a.text)}</textarea>` :
      `<div class="options">${q.options.map((v,k) => {
        const picked = a.selected.includes(k);
        const status = a.submitted && q.answer.includes(k) ? 'correct' :
          picked ? (a.submitted ? 'wrong' : 'selected') : '';
        return `<button type="button" class="option ${status}" data-pick="${k}" aria-pressed="${picked}"
          ${a.submitted ? 'disabled' : ''}>${letter(k)}　${prose(v)}${picked ? '　✓ 已选' : ''}</button>`;
      }).join('')}</div>`;
    return `<article class="question" data-question="${q.id}" data-order="${i}">
      <div class="question-head"><span class="q-no">${pad(i+1)}</span>
        <div><small>${esc(q.label || types[q.type])} · ${origins[q.origin]}${q.file?" · "+esc(q.file):""}</small>
        <div class="q-prompt">${prose(q.prompt)}</div></div></div>
      ${q.ref ? reference(q.ref) : ''}${controls}
      ${a.hint ? `<details class="hints" open><summary>提示 · ${a.hint} / ${q.hints.length}</summary>${sequence(q.hints.slice(0,a.hint))}</details>` : ''}
      <div class="question-actions">
        ${a.submitted ? action('retry','重做') : action('submit','提交答案','')}
        ${!a.submitted && a.hint < q.hints.length ? action('hint',a.hint ? '下一条提示' : '看提示') : ''}
        ${action('favorite', a.favorite ? '已收藏 · 取消' : '收藏', a.favorite ? 'star saved' : 'star')}
        <a href="${topicLink(t)}" class="review-link">复习 · ${esc(t.title)} ↗</a>
      </div>
      ${a.submitted ? answer(q,a) : ''}</article>`;
  }
  function quizAction(card, button) {
    const q = lookup(course.questions,card.dataset.question);
    const a = state.questions[q.id];
    const key = button.dataset.action;
    const pick = button.dataset.pick;
    if (pick !== undefined || key === 'hint') begin(q);
    if (pick !== undefined) {
      const i = Number(pick);
      if (q.type === 'single') a.selected = [i];
      else if (a.selected.includes(i)) a.selected = a.selected.filter(v => v !== i);
      else a.selected.push(i);
    } else if (key === 'hint') a.hint++;
    else if (key === 'favorite') a.favorite = !a.favorite;
    else if (key === 'retry') {
      Object.assign(a, blankQuestion(), {favorite:a.favorite, wrong:a.wrong});
      delete a.attemptId;
    } else if (key === 'submit') {
      if (!(q.type === 'short' ? a.text.trim() : a.selected.length)) return notify('请先完成作答');
      a.submitted = true;
      if (q.type !== 'short') {
        a.grade = a.selected.length === q.answer.length && q.answer.every(i => a.selected.includes(i));
        a.wrong = !a.grade;
      }
      logAttempt(q, a);
    } else if (key === 'self') {
      a.grade = a.checks.length === q.rubric.length;
      a.wrong = !a.grade;
      const log = state.attempts.find(row => row.id === a.attemptId && row.challengeId === q.id);
      if (log) Object.assign(log,{correct:a.grade, level:!a.grade?1:a.hint?2:3});
    } else return;
    activity(q.topic);
    nav();
    const order = Number(card.dataset.order);
    card.outerHTML = question(q,order);
    const selector = pick !== undefined ? `[data-pick="${pick}"]` :
      key === 'submit' ? '[data-action=retry]' : `[data-action="${key}"]`;
    $(`[data-question="${q.id}"] ${selector}`)?.focus({preventScroll:true});
    if (section === 'wrong' && a.grade === true) notify('已掌握，下次打开时将从错题移除');
    if (section === 'saved' && key === 'favorite' && !a.favorite) notify('已取消收藏');
  }

  function chapterQuiz(selected) {
    const items = course.questions.filter(q => q.stage === 'chapter');
    const groups = chapters().map(chapter => {
      const questions = items.filter(q => lookup(course.topics,q.topic).chapter === chapter);
      if (!questions.length) return '';
      return `<section class="content-card chapter" data-chapter="${questions[0].topic}">
        <h2>${esc(chapter)}</h2>${questions.map(question).join('')}</section>`;
    });
    const first = items.find(q => lookup(course.topics,q.topic).chapter === selected?.chapter);
    if (first) requestAnimationFrame(() => $(`[data-chapter="${first.topic}"]`)?.scrollIntoView());
    return items.length ? groups.join('') : '<div class="empty">当前课程暂未设置章节题，请先完成随堂自测。</div>';
  }
  function notes() {
    const entries = course.topics.filter(t => state.topics[t.id].dates.length);
    return entries.map(t => {
      const data = state.topics[t.id];
      return `<div class="result"><a href="${topicLink(t)}"><b>${esc(t.title)} ↗</b></a>
        <small>${data.done ? '已掌握' : '学习中'} · ${data.dates.map(esc).join('、')}</small>
        <div class="note-text">${esc(data.note)}</div></div>`;
    }).join('') || '<div class="empty">打开知识点、做题或记录笔记后，这里会显示实际学习日期。</div>';
  }
  function sources() {
    return `<div class="content-card"><h2>资料索引</h2>${course.sources.map(s => source(s)).join('')}
      <div class="section"><h2>资料覆盖情况</h2>${course.coverage.map(item =>
        `<div class="coverage-row"><div><b>${esc(item.label)}</b>　<span class="priority normal">${esc(item.status)}</span></div>
          <small>${esc(item.note)}</small></div>`).join('')}</div></div>`;
  }
  function content(id) {
    if (current) return lesson(current);
    if (section === 'home') return overview();
    const heading = pageHeading(screens[section]);
    if (section === 'chapter') return heading + chapterQuiz(lookup(course.topics,id));
    if (section === 'quick') return heading + `<div class="content-card quick">${sequence(course.quick)}</div>`;
    if (section === 'sources') return heading + sources();
    if (section === 'notes') return heading + `<div class="search-results">${notes()}</div>`;
    const questions = selectedQuestions(section);
    return heading + (questions.length ? `<div class="content-card">${questions.map(question).join('')}</div>` :
      `<div class="empty">${section === 'wrong' ? '暂无待巩固的错题。' : '点击题目下方的“收藏”，即可在这里找到它。'}<br><a href="${addr(hasTests() ? 'chapter' : 'home')}">${hasTests() ? '进入章节自测' : '返回复习清单'} →</a></div>`);
  }

  const normalized = text => text.normalize('NFKC').toLowerCase().replace(/\s+/g,'');
  const searchIndex = courses.flatMap(c => c.topics.map(t => {
    const questions = c.questions.filter(q => q.topic === t.id);
    const fields = [c.subject,c.title,t.chapter,t.title,...t.aliases,t.intro,t.why,t.reason,
      t.explanation,...t.steps,t.example.prompt,...t.example.steps,t.example.answer,...t.pitfalls,
      ...(t.blocks||[]).flatMap(b => [b.label,b.text]), ...Object.keys(t.starterFiles||{}),
      ...t.related.map(link => link.label),...t.refs.flatMap(r => [lookup(c.sources,r.source).title,r.location,r.note])];
    return {c,t, body:normalized(fields.join(' ')), questions:questions.map(q => ({
      q, body:normalized([q.prompt,...(q.options || []),...q.hints,q.explanation,...(q.rubric || []),
        q.type === 'short' ? q.answer : '',q.ref?.location,q.ref?.note].join(' '))}))};
  }));
  const handouts = courses.flatMap(c => [
    ['home', [c.scope,c.overview]],
    ['quick', c.quick],
    ['sources', [...c.sources.flatMap(s => [s.title,s.edition,s.path,s.url]),
      ...c.coverage.flatMap(row => [row.label,row.status,row.note])]]
  ].map(([path, texts]) => ({c, path, body:normalized(texts.join(' '))})));
  function search() {
    const term = normalized($('#search').value);
    if (!term) return render(false);
    const results = [];
    for (const {c,t,body,questions} of searchIndex) {
      if (body.includes(term) || normalized(memory.get(c.id).topics[t.id].note).includes(term)) {
        results.push(`<a class="result" href="${topicLink(t,c)}"><b>${esc(t.title)}</b>
          <small>${esc(c.subject)} · ${esc(t.chapter)} · ${t.aliases.map(esc).join(' / ')}</small></a>`);
      }
      for (const row of questions) {
        if (!row.body.includes(term)) continue;
        const q = row.q;
        const target = q.stage === 'chapter' ? 'chapter/' : 'topic/';
        results.push(`<a class="result" href="${addr(target + t.id + '/' + q.id,c)}">
          <b>${esc(q.prompt)}</b><small>${esc(c.subject)} · ${esc(t.title)} · ${types[q.type]}</small></a>`);
      }
    }
    for (const {c,path,body} of handouts) {
      if (body.includes(term)) results.push(
        '<a class="result" href="' + addr(path,c) + '"><b>' + screens[path] +
        '</b><small>' + esc(c.title) + '</small></a>');
    }
    $('#crumb').textContent = '检索全部课程';
    $('#app').innerHTML = `<div class="page">${pageHeading('搜索结果 · ' + results.length)}
      <div class="search-results">${results.join('') || '<div class="empty">换个关键词试试，按 Esc 可退出搜索。</div>'}</div></div>`;
    window.scrollTo({top:0, behavior:'instant'});
  }
  function toggleNav(expanded) {
    $('.sidebar').classList.toggle('expanded',expanded);
    $('#toggle-nav').setAttribute('aria-expanded',String(expanded));
    $('#toggle-nav').textContent = expanded ? '收起' : '目录';
  }
  $('#toggle-nav').addEventListener('click', () => toggleNav(!$('.sidebar').classList.contains('expanded')));
  function render(track = true) {
    toggleNav(false);
    const [courseId, page, id, questionId] = location.hash.slice(1).split('/');
    if (course?.id !== courseId) $('#feedback-notes').checked = false;
    course = lookup(courses,courseId) || courses[0];
    state = memory.get(course.id);
    current = page === 'topic' ? lookup(course.topics,id) : null;
    section = current ? 'topic' : Object.hasOwn(screens,page) ? page : 'home';
    if (current && track) activity(current.id);
    $('#search').value = '';
    $('#clock').textContent = date();
    $('#crumb').textContent = (current?.chapter === course.subject ? course.title : course.subject) + '　/　' + (current ? current.chapter : screens[section]);
    nav();
    $('#app').innerHTML = `<div class="page">${content(id)}</div>`;
    window.scrollTo({top:0, behavior:'instant'});
    if (questionId && lookup(course.questions,questionId)) {
      requestAnimationFrame(() => $(`[data-question="${questionId}"]`)?.scrollIntoView());
    }
  }
  document.addEventListener('input', e => {
    const input = e.target;
    if (input.id === 'search') return search();
    if (input.id === 'note') {
      state.topics[current.id].note = input.value;
      activity(current.id);
    }
    const card = input.closest('[data-question]');
    if (!card) return;
    const q = lookup(course.questions,card.dataset.question);
    const a = state.questions[q.id];
    if (input.classList.contains('short-input')) { begin(q); a.text = input.value; }
    else if (input.hasAttribute('data-error')) {
      const log = state.attempts.find(row => row.id === a.attemptId && row.challengeId === q.id);
      if (log) log.errorTags = Array.from(card.querySelectorAll('[data-error]:checked'), el => el.dataset.error);
    }
    else if (input.hasAttribute('data-check')) {
      a.checks = Array.from(card.querySelectorAll('[data-check]:checked'), el => Number(el.dataset.check));
    } else return;
    activity(q.topic);
  });
  document.addEventListener('click', e => {
    const link = e.target.closest('a');
    if (link?.classList.contains('skip')) {
      e.preventDefault();
      $('#content').focus();
      return;
    }
    if (link && link.hash && link.getAttribute('href') === location.hash) {
      e.preventDefault();
      render();
      return;
    }
    const button = e.target.closest('button');
    if (!button) return;
    const card = button.closest('[data-question]');
    if (card) return quizAction(card,button);
    if (button.dataset.jump) {
      const block = document.getElementById(button.dataset.jump);
      if (block.tagName === 'DETAILS') block.open = true;
      block.scrollIntoView();
    }
    if (button.dataset.action === 'done') {
      const p = state.topics[current.id];
      p.done = !p.done;
      activity(current.id);
      button.textContent = p.done ? '已掌握 ✓ · 撤销' : '标为已掌握';
      nav();
    }
    if (button.dataset.action === 'export') exportFile();
    if (button.dataset.action === 'feedback') exportFeedback();
    if (button.hasAttribute('data-starter') && current) {
      const [path,body] = Object.entries(current.starterFiles)[Number(button.dataset.starter)];
      download(path.split('/').pop(),body,'text/plain;charset=utf-8');
    }
    if (button.dataset.action === 'import') $('#import-file').click();
  });
  document.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      $('#search').focus();
      $('#search').select();
    }
    if (e.key === 'Escape' && $('#search').value) render(false);
  });
  $('#brand-title').textContent = courses.length > 1 ? title : courses[0].subject + '复习';
  window.addEventListener('hashchange', () => render());
  render();
})();
