// Run as one awaited expression in a clean browser context on the generated probability example.
// No packages required. The test writes sample study records and intercepts the backup download.
(async () => {
  const checks = [];
  const $ = selector => document.querySelector(selector);
  const click = selector => {
    const node = $(selector);
    if (!node) throw Error('Missing ' + selector);
    node.click();
  };
  const check = (condition, message) => {
    if (!condition) throw Error(message);
    checks.push(message);
  };
  const type = (selector, value) => {
    $(selector).value = value;
    $(selector).dispatchEvent(new Event('input', {bubbles:true}));
  };
  const go = async path => {
    const hash = '#probability/' + path;
    if (hash === location.hash) {
      click('[href="' + hash + '"]');
    } else {
      const change = new Promise(resolve => window.addEventListener('hashchange',resolve,{once:true}));
      click('[href="' + hash + '"]');
      await change;
    }
  };
  const pause = () => new Promise(resolve => setTimeout(resolve,25));
  const first = '[data-question="rain-denominator"] ';
  const second = '[data-question="joint"] ';
  const saved = () => JSON.parse(localStorage.getItem('course-review:v1:probability'));
  check($('.priority-row') && document.body.innerText.includes('优先复习清单'), 'priority overview');
  type('#search','条件反转');
  check(!!$('.result[href="#probability/topic/bayes"]'), 'alias lookup');
  type('#search','被标记的产品');
  check(!!$('.result[href="#probability/topic/bayes/prior"]'), 'question lookup');
  type('#search','');
  await go('topic/conditional');
  check($('#theory') && $('#example') && $('#refs').innerText.includes('通勤记录'), 'lesson and source');
  check(!$(first+'.answer-box'), 'solution hidden initially');
  click(first+'[data-action=submit]');
  check(!$(first+'.answer-box'), 'require attempt');
  click(first+'[data-action=hint]');
  check($(first+'.hints').innerText.includes('只看雨天'), 'hint');
  click(first+'[data-pick="0"]');
  click(first+'[data-action=submit]');
  check($(first+'.answer-box').innerText.includes('错题') && saved().questions['rain-denominator'].wrong, 'automatic grading');
  click(first+'[data-action=favorite]');
  const note = '分母 <b>只看雨天</b>';
  type('#note',note);
  click('[data-action=done]');
  type(second+'.short-input','0.15');
  await go('wrong');
  check($(first+'[data-action=retry]') && !$(second+'.short-input'),'wrong list');
  click(first+'[data-action=retry]');
  check(!$(first+'.answer-box') && saved().questions['rain-denominator'].wrong, 'retry hides answer and retains flag');
  click(first+'[data-pick="2"]');
  click(first+'[data-action=submit]');
  await go('saved');
  check($(first+'.answer-box') && !saved().questions['rain-denominator'].wrong,'favorite and successful retry');
  await go('topic/conditional');
  check($(second+'.short-input').value === '0.15', 'saved draft');
  click(second+'[data-action=submit]');
  click(second+'[data-check="0"]');
  click(second+'[data-action=self]');
  check(saved().questions.joint.wrong,'incomplete self-assessment');
  click(second+'[data-check="1"]');
  click(second+'[data-action=self]');
  check(saved().questions.joint.grade === true,'full rubric');
  await go('notes');
  check($('.note-text').textContent === note && !$('.note-text b') &&
    $('#app').innerText.includes($('#clock').textContent) && saved().topics.conditional.done,
    'escaped note, local date and mastery');
  await go('topic/independent');
  for (const choice of [3,0,2]) click('[data-pick="'+choice+'"]');
  click('[data-action=submit]');
  check(saved().questions['event-pair'].grade === true, 'unordered multiple-choice');
  await go('chapter');
  check($('[data-question="factory"]') && $('[data-question="relation-check"]'),'chapter tests');
  await go('quick');
  check($('.quick li'), 'quick review');
  await go('sources');
  check($('.coverage-row'), 'coverage table');
  const originalClick = HTMLAnchorElement.prototype.click;
  const originalConfirm = window.confirm;
  let backup;
  try {
    HTMLAnchorElement.prototype.click = function() { backup = fetch(this.href).then(r => r.blob()); };
    click('[data-action=export]');
    backup = await backup;
    check(backup && backup.size > 0,'export');
  } finally { HTMLAnchorElement.prototype.click = originalClick; }
  await go('topic/conditional');
  type('#note','modified');
  const restore = async (blob, condition) => {
    const dt = new DataTransfer();
    dt.items.add(new File([blob],'records.json',{type:'application/json'}));
    $('#import-file').files = dt.files;
    $('#import-file').dispatchEvent(new Event('change'));
    for(let i=0;i<60 && !condition();i++) await pause();
  };
  try {
    window.confirm = () => true;
    await restore('{"version":1,"courses":{"probability":{"topics":[]}}}', () => $('#toast').textContent.includes('导入失败'));
    check($('#note').value === 'modified' && $('#toast').textContent.includes('导入失败'), 'invalid import leaves records intact');
    await restore(backup, () => $('#note').value === note);
    check($('#note').value === note && saved().topics.conditional.note === note, 'import restoration');
  } finally { window.confirm = originalConfirm; }
  await go('home');
  return {ok:true, checks};
})()
