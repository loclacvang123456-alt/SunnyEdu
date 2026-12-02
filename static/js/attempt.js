import {createPirateGame} from './pirate-game.js?v=12';
import {createThreeGame} from './three-games.js?v=2';
import {appendRichText} from './rich-text.js?v=1';

const root = document.querySelector('#exercise');
const form = document.querySelector('#exercise-form');
const container = document.querySelector('#questions');
const status = document.querySelector('#save-status');
const message = document.querySelector('#exercise-message');
const receipt = document.querySelector('#submission-receipt');
const receiptText = document.querySelector('#submission-receipt-text');
const retry = document.querySelector('#retry-save');
const empty = document.querySelector('#exercise-empty');
const submitButton = document.querySelector('#submit-attempt');
const practiceNavigation = document.querySelector('#practice-navigation');
const previousQuestion = document.querySelector('#previous-question');
const nextQuestion = document.querySelector('#next-question');
const questionProgress = document.querySelector('#question-progress');
const attemptId = root.dataset.attemptId;
const csrf = form.querySelector('[name=csrfmiddlewaretoken]').value;
const api = `/api/v1/attempts/${encodeURIComponent(attemptId)}/`;
const states = new Map();
let attemptRevision = 0;
let pendingSubmission = null;
let submitting = false;
let requiresReload = false;
let activeQuestion = 0;
let practiceEditable = false;
let feedbackOn = true;
let timerInterval = null;
let autoSubmittingTimeout = false;
let visibilityActive = root.dataset.attemptStatus === 'IN_PROGRESS';
const visibilityKey = `sunny-visibility-${attemptId}`;
let visibilityInFlight = Promise.resolve();
function readVisibility() {
  try { return JSON.parse(sessionStorage.getItem(visibilityKey)) || {hiddenAt: null, pending: []}; }
  catch { return {hiddenAt: null, pending: []}; }
}
function writeVisibility(data) {
  try { sessionStorage.setItem(visibilityKey, JSON.stringify(data)); } catch { /* Storage can be unavailable. */ }
}
function flushVisibility() {
  visibilityInFlight = visibilityInFlight.then(async () => {
    let data = readVisibility();
    while (data.pending.length && visibilityActive) {
      const event = data.pending[0];
      let response;
      try {
        response = await fetch(`${api}visibility/`, {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf}, body: JSON.stringify(event)});
      } catch { return; }
      if (!response.ok) return;
      data = readVisibility();
      data.pending = data.pending.filter(item => item.id !== event.id);
      writeVisibility(data);
    }
  });
  return visibilityInFlight;
}
function trackVisibility() {
  if (!visibilityActive) return;
  const data = readVisibility();
  if (document.hidden) {
    if (data.hiddenAt === null) data.hiddenAt = Date.now();
  } else if (data.hiddenAt !== null) {
    const duration = Math.min(86400000, Math.max(0, Date.now() - data.hiddenAt));
    if (crypto.randomUUID) data.pending.push({id: crypto.randomUUID(), duration_ms: duration});
    data.hiddenAt = null;
  }
  writeVisibility(data);
  if (!document.hidden) flushVisibility();
}
document.addEventListener('visibilitychange', trackVisibility);
window.addEventListener('online', flushVisibility);
trackVisibility();

function showPracticeQuestion(index) {
  const panels = [...container.querySelectorAll(':scope > .question')];
  if (!panels.length) return;
  activeQuestion = Math.max(0, Math.min(index, panels.length - 1));
  panels.forEach((panel, i) => {
    const isCurrent = i === activeQuestion;
    panel.hidden = !isCurrent;
    if (!isCurrent) {
      panel.style.setProperty('display', 'none', 'important');
    } else {
      panel.style.removeProperty('display');
    }
  });
  const stateList = [...states.values()];
  stateList.forEach((s, i) => s.threeGame?.setActive(i === activeQuestion));
  const gameQuestion = panels[activeQuestion].dataset.gameQuestion === 'true';
  const currentState = stateList[activeQuestion];
  const lockStepNav = feedbackOn && practiceEditable;
  const isManualOnly = currentState && !CHECKABLE.has(currentState.type);
  root.dataset.gameEnabled = String(gameQuestion);
  document.body.classList.toggle('is-pirate-game-mode', gameQuestion);
  practiceNavigation.hidden = gameQuestion;
  previousQuestion.disabled = lockStepNav || activeQuestion === 0;
  previousQuestion.hidden = lockStepNav || activeQuestion === 0;
  nextQuestion.disabled = (lockStepNav && !isManualOnly) || activeQuestion === panels.length - 1;
  nextQuestion.hidden = (lockStepNav && !isManualOnly) || activeQuestion === panels.length - 1;
  const hideBottomSubmit = lockStepNav && !isManualOnly;
  submitButton.hidden = !practiceEditable || activeQuestion !== panels.length - 1 || hideBottomSubmit;
  questionProgress.textContent = `${activeQuestion + 1} / ${panels.length}`;
  requestAnimationFrame(() => { for (const state of states.values()) state.drawMatchLines?.(); });
}

function gameBusy() { return [...states.values()].some(state => state.gameMode && (!state.gameReady || state.game?.hasPending())); }
previousQuestion.addEventListener('click', () => { if (gameBusy()) return notify('Hãy chờ game lưu lựa chọn hoặc kiểm tra hình ảnh.', true); showPracticeQuestion(activeQuestion - 1); });
nextQuestion.addEventListener('click', () => { if (gameBusy()) return notify('Hãy chờ game lưu lựa chọn hoặc kiểm tra hình ảnh.', true); showPracticeQuestion(activeQuestion + 1); });

function notify(text, isError = false) {
  message.hidden = !text;
  message.textContent = text;
  message.setAttribute('role', isError ? 'alert' : 'status');
}

function updateStatus() {
  const all = [...states.values()];
  const blocked = all.some(s => s.error || s.conflict);
  const pending = all.some(s => s.dirty || s.saving);
  retry.hidden = !all.some(s => s.error && !s.conflict);
  status.dataset.state = blocked ? 'error' : pending ? 'pending' : 'saved';
  status.textContent = blocked ? 'Chưa lưu được' : pending ? 'Đang lưu…' : 'Đã lưu';
}

function make(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function readInput(state) {
  if (state.type === 'TEXT' || state.type === 'SENTENCE_TRANSFORM' || state.type === 'WORD_FORM') return {text_answer: state.input.value};
  if (state.gameMode) return {option_ids: state.shot ? [state.shot.option_id] : []};
  if (state.type === 'WORD_ORDER') return {ordered_option_ids: [...state.answer.querySelectorAll(':scope > .word-tile')].map(tile => tile.dataset.optionId)};
  if (state.type === 'MATCH_IMAGE') return {match_pairs: [...state.matches].map(([image_id, word_id]) => ({image_id, word_id}))};
  return {option_ids: [...state.field.querySelectorAll('input:checked')].map(el => el.value)};
}

function writeInput(state, data) {
  if (state.type === 'TEXT' || state.type === 'SENTENCE_TRANSFORM' || state.type === 'WORD_FORM') state.input.value = data.text_answer || '';
  else if (state.gameMode) return;
  else if (state.type === 'WORD_ORDER') {
    const tiles = new Map([...state.field.querySelectorAll('.word-tile')].map(tile => [tile.dataset.optionId, tile]));
    for (const tile of tiles.values()) state.bank.append(tile);
    for (const id of data.ordered_option_ids || []) {
      const tile = tiles.get(id);
      if (tile) state.answer.append(tile);
    }
    for (const tile of tiles.values()) {
      if (!state.answer.contains(tile)) state.bank.append(tile);
    }
  }
  else if (state.type === 'MATCH_IMAGE') {
    state.matches = new Map((data.match_pairs || []).map(pair => [pair.image_id, pair.word_id]));
    state.updateMatchDisplay();
  } else {
    const selected = new Set(data.selected_options || []);
    state.field.querySelectorAll('input').forEach(el => { el.checked = selected.has(el.value); });
  }
}

function conflictUI(state) {
  state.issue.replaceChildren();
  state.issue.append(make('p', 'Câu này đã được thay đổi ở nơi khác. Em chọn bản muốn giữ.'));
  const server = make('button', 'Dùng bản đã lưu', 'button secondary');
  const mine = make('button', 'Giữ bản em đang nhập', 'button secondary');
  server.type = mine.type = 'button';
  server.addEventListener('click', async () => {
    try {
      const current = await fetchAttempt();
      const question = current.questions.find(q => q.question_id === state.id);
      if (!question) throw new Error('Không tìm thấy câu hỏi.');
      writeInput(state, question);
      state.revision = question.response_revision;
      state.dirty = state.conflict = state.error = false;
      state.issue.replaceChildren();
      updateStatus();
    } catch (err) { notify(err.message, true); }
  });
  mine.addEventListener('click', async () => {
    try {
      const current = await fetchAttempt();
      const question = current.questions.find(q => q.question_id === state.id);
      if (!question) throw new Error('Không tìm thấy câu hỏi.');
      state.revision = question.response_revision;
      state.conflict = state.error = false;
      state.dirty = true;
      state.issue.replaceChildren();
      await save(state);
    } catch (err) { notify(err.message, true); }
  });
  state.issue.append(server, document.createTextNode(' '), mine);
}

async function fetchAttempt() {
  const response = await fetch(api, {credentials: 'same-origin', cache: 'no-store', headers: {'Accept': 'application/json'}});
  if (response.status === 401) throw new Error('Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại rồi quay lại bài.');
  if (!response.ok) throw new Error('Không tải được bài. Em hãy thử lại.');
  const payload = await response.json();
  attemptRevision = Math.max(attemptRevision, payload.data.revision);
  root.dataset.revision = String(attemptRevision);
  return payload.data;
}

async function save(state) {
  if (!state.dirty || state.saving || state.conflict) return;
  clearTimeout(state.timer);
  state.saving = true;
  state.error = false;
  const sentGeneration = state.generation;
  const body = {...readInput(state), expected_revision: state.revision};
  updateStatus();
  try {
    const response = await fetch(`${api}responses/${encodeURIComponent(state.id)}/`, {
      method: 'PUT', credentials: 'same-origin', headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf}, body: JSON.stringify(body)
    });
    if (response.status === 409) {
      state.conflict = true;
      conflictUI(state);
    } else if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(response.status === 401 ? 'Phiên đăng nhập đã hết hạn. Hãy giữ trang này mở và đăng nhập lại.' : (payload.error?.message || 'Chưa gửi được thay đổi. Em giữ trang này mở.'));
    } else {
      const payload = await response.json();
      state.revision = payload.data.response_revision;
      attemptRevision = Math.max(attemptRevision, payload.data.attempt_revision);
      root.dataset.revision = String(attemptRevision);
      state.dirty = state.generation !== sentGeneration;
      state.issue.replaceChildren();
      notify('');
    }
  } catch (err) {
    state.error = true;
    notify(err.message || 'Chưa gửi được thay đổi. Em giữ trang này mở.', true);
  } finally {
    state.saving = false;
    updateStatus();
    if (state.dirty && !state.error && !state.conflict) save(state);
  }
}

function changed(state) {
  state.generation += 1;
  state.dirty = true;
  state.error = false;
  clearTimeout(state.timer);
  if (!state.conflict) state.timer = setTimeout(() => save(state), 1000);
  updateStatus();
}

const CHECKABLE = new Set(['SINGLE_CHOICE', 'MULTIPLE_CHOICE', 'STRESS_CHOICE', 'WORD_ORDER', 'MATCH_IMAGE', 'SENTENCE_TRANSFORM', 'WORD_FORM']);

function addAnswerKey(state, text) {
  if (!text) return;
  const box = make('div', `✓ Đáp án đúng: ${text}`, 'instant-answer-key');
  (state.answerRow || state.field).append(box);
}

function showFeedback(state, fb, animate = false) {
  state.feedback = fb;
  state.field.disabled = true;
  state.field.dataset.checked = 'true';
  state.checkButton = null;
  state.panel?.querySelectorAll('.instant-answer-key').forEach(el => el.remove());
  state.renderFeedback?.(fb, animate);
  if (state.actionBar) {
    state.actionBar.replaceChildren();
    const isPractice = root.dataset.mode === 'PRACTICE';
    const hasNext = state.questionIndex < state.totalQuestions - 1;
    if (hasNext) {
      const nextBtn = make('button', 'Câu tiếp →', 'button primary instant-next-btn');
      nextBtn.type = 'button';
      nextBtn.addEventListener('click', () => {
        if (isPractice) {
          showPracticeQuestion(state.questionIndex + 1);
        } else {
          const panels = container.querySelectorAll(':scope > .question');
          panels[state.questionIndex + 1]?.scrollIntoView({behavior: 'smooth', block: 'center'});
        }
      });
      state.actionBar.append(nextBtn);
    } else if (isPractice && practiceEditable) {
      const finishBtn = make('button', 'Nộp bài', 'button primary instant-next-btn');
      finishBtn.type = 'button';
      finishBtn.addEventListener('click', () => doSubmit(false));
      state.actionBar.append(finishBtn);
    }
  }
  if (animate) {
    if (fb.correct) playCorrectSound();
    else playWrongSound();
  }
}

async function checkAnswer(state) {
  if (state.checking || state.feedback || state.conflict) return;
  if (isBlank(state)) { notify('Em hãy trả lời trước khi kiểm tra.', true); return; }
  clearTimeout(state.timer);
  state.checking = true;
  state.field.disabled = true;
  if (state.checkButton) state.checkButton.disabled = true;
  try {
    while (state.saving) await new Promise(resolve => setTimeout(resolve, 50));
    if (state.conflict) return;
    const body = {...readInput(state), expected_revision: state.revision};
    const response = await fetch(`${api}responses/${encodeURIComponent(state.id)}/check/`, {
      method: 'POST', credentials: 'same-origin',
      headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf},
      body: JSON.stringify(body),
    });
    if (response.status === 409) {
      state.conflict = true;
      conflictUI(state);
    } else if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      notify(payload.error?.message || 'Chưa kiểm tra được đáp án.', true);
    } else {
      const payload = await response.json();
      state.revision = payload.data.response_revision;
      attemptRevision = Math.max(attemptRevision, payload.data.attempt_revision);
      root.dataset.revision = String(attemptRevision);
      state.dirty = state.error = false;
      state.issue.replaceChildren();
      notify('');
      showFeedback(state, payload.data.feedback, true);
    }
  } catch (err) {
    notify(err.message || 'Chưa kiểm tra được đáp án.', true);
  } finally {
    state.checking = false;
    if (!state.feedback) {
      state.field.disabled = false;
      if (state.checkButton) state.checkButton.disabled = false;
    }
    updateStatus();
  }
}

/* --- SFX & VFX Synthesizer for Instant Feedback --- */
let audioCtx = null;
function getAudioContext() {
  if (!audioCtx) {
    const AudioContext = window.AudioContext || window.webkitAudioContext;
    if (AudioContext) audioCtx = new AudioContext();
  }
  if (audioCtx && audioCtx.state === 'suspended') {
    audioCtx.resume().catch(() => {});
  }
  return audioCtx;
}

function playCorrectSound() {
  try {
    const ctx = getAudioContext();
    if (!ctx) return;
    const now = ctx.currentTime;
    const notes = [523.25, 659.25];
    notes.forEach((freq, idx) => {
      const start = now + idx * 0.09;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(freq, start);
      gain.gain.setValueAtTime(0.001, start);
      gain.gain.linearRampToValueAtTime(0.085, start + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, start + 0.26);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(start);
      osc.stop(start + 0.28);
    });
  } catch (e) {}
}

function playWrongSound() {
  try {
    const ctx = getAudioContext();
    if (!ctx) return;
    const now = ctx.currentTime;
    const notes = [310, 230];
    notes.forEach((freq, idx) => {
      const start = now + idx * 0.1;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'triangle';
      osc.frequency.setValueAtTime(freq, start);
      gain.gain.setValueAtTime(0.001, start);
      gain.gain.linearRampToValueAtTime(0.065, start + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, start + 0.24);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(start);
      osc.stop(start + 0.26);
    });
  } catch (e) {}
}

function spawnConfetti(originEl) {
  const rect = originEl.getBoundingClientRect();
  const startX = rect.left + rect.width / 2;
  const startY = rect.top + rect.height / 2;
  const colors = ['#22c55e', '#3b82f6', '#f59e0b', '#ec4899', '#8b5cf6', '#10b981'];

  for (let i = 0; i < 26; i++) {
    const p = document.createElement('div');
    p.className = 'confetti-particle';
    const angle = Math.random() * 2 * Math.PI;
    const distance = 50 + Math.random() * 110;
    const dx = Math.cos(angle) * distance;
    const dy = Math.sin(angle) * distance - 20;
    const rot = (Math.random() - 0.5) * 720;
    const size = 6 + Math.random() * 8;

    p.style.left = `${startX}px`;
    p.style.top = `${startY}px`;
    p.style.width = `${size}px`;
    p.style.height = `${size * (Math.random() > 0.5 ? 1 : 1.6)}px`;
    p.style.backgroundColor = colors[Math.floor(Math.random() * colors.length)];
    p.style.setProperty('--dx', `${dx}px`);
    p.style.setProperty('--dy', `${dy}px`);
    p.style.setProperty('--rot', `${rot}deg`);

    document.body.append(p);
    setTimeout(() => p.remove(), 1200);
  }
}

function triggerShake(element) {
  element.classList.remove('option--instant-wrong');
  void element.offsetWidth;
  element.classList.add('option--instant-wrong');
}

/* --- Fullscreen Enforcement & 5s Auto Submit --- */
let fsTimer = null;
let fsRemaining = 5;
let fsWarningModal = null;
let fsGateModal = null;
let fsGatePassed = false;

function isFullscreen() {
  return Boolean(document.fullscreenElement || document.webkitFullscreenElement || document.mozFullScreenElement || document.msFullscreenElement);
}

function requestFullscreen() {
  const docEl = document.documentElement;
  const fn = docEl.requestFullscreen || docEl.webkitRequestFullscreen || docEl.mozRequestFullScreen || docEl.msRequestFullscreen;
  if (fn) {
    return fn.call(docEl).catch(() => {});
  }
  return Promise.resolve();
}

function cleanupFullscreen() {
  if (fsTimer) {
    clearInterval(fsTimer);
    fsTimer = null;
  }
  if (fsWarningModal) {
    fsWarningModal.remove();
    fsWarningModal = null;
  }
  if (fsGateModal) {
    fsGateModal.remove();
    fsGateModal = null;
  }
  document.removeEventListener('fullscreenchange', handleFullscreenState);
  document.removeEventListener('webkitfullscreenchange', handleFullscreenState);
  document.removeEventListener('mozfullscreenchange', handleFullscreenState);
  document.removeEventListener('MSFullscreenChange', handleFullscreenState);
  document.removeEventListener('visibilitychange', handleFullscreenState);
}

function handleFullscreenState() {
  if (!practiceEditable || submitting) return;
  if (!fsGatePassed) return;

  const valid = isFullscreen() && !document.hidden;

  if (valid) {
    if (fsTimer) {
      clearInterval(fsTimer);
      fsTimer = null;
    }
    fsRemaining = 5;
    if (fsWarningModal) {
      fsWarningModal.remove();
      fsWarningModal = null;
    }
  } else {
    if (!fsTimer) {
      fsRemaining = 5;
      showFullscreenWarning();
      fsTimer = setInterval(() => {
        fsRemaining--;
        updateFullscreenWarningText();
        if (fsRemaining <= 0) {
          clearInterval(fsTimer);
          fsTimer = null;
          if (fsWarningModal) {
            const desc = fsWarningModal.querySelector('.fs-modal-desc');
            if (desc) desc.textContent = 'Đã hết 5 giây ngoài toàn màn hình. Hệ thống đang tự động kết thúc và nộp bài làm...';
          }
          doSubmit(true);
        }
      }, 1000);
    }
  }
}

function showFullscreenWarning() {
  if (fsWarningModal) return;
  fsWarningModal = document.createElement('div');
  fsWarningModal.className = 'fs-modal-overlay';
  fsWarningModal.innerHTML = `
    <div class="fs-modal-card is-warning" role="alertdialog" aria-modal="true">
      <div class="fs-modal-icon">⚠️</div>
      <h2 class="fs-modal-title">CẢNH BÁO RỜI TOÀN MÀN HÌNH!</h2>
      <div class="fs-countdown-badge" id="fs-count">5</div>
      <p class="fs-modal-desc">Em đã thoát toàn màn hình hoặc đổi tab! Bài làm sẽ <strong>tự động nộp và kết thúc</strong> nếu không quay lại trong <span id="fs-count-text">5</span> giây!</p>
      <button type="button" class="button primary fs-btn-action" id="fs-resume-btn">Quay lại toàn màn hình ngay</button>
    </div>
  `;
  document.body.append(fsWarningModal);
  const btn = fsWarningModal.querySelector('#fs-resume-btn');
  if (btn) {
    btn.addEventListener('click', async () => {
      await requestFullscreen();
      handleFullscreenState();
    });
  }
}

function updateFullscreenWarningText() {
  if (!fsWarningModal) return;
  const countEl = fsWarningModal.querySelector('#fs-count');
  const countText = fsWarningModal.querySelector('#fs-count-text');
  if (countEl) countEl.textContent = String(Math.max(0, fsRemaining));
  if (countText) countText.textContent = String(Math.max(0, fsRemaining));
}

function initFullscreenEnforcement() {
  if (!practiceEditable) return;

  document.addEventListener('fullscreenchange', handleFullscreenState);
  document.addEventListener('webkitfullscreenchange', handleFullscreenState);
  document.addEventListener('mozfullscreenchange', handleFullscreenState);
  document.addEventListener('MSFullscreenChange', handleFullscreenState);
  document.addEventListener('visibilitychange', handleFullscreenState);

  if (isFullscreen()) {
    fsGatePassed = true;
    return;
  }

  fsGateModal = document.createElement('div');
  fsGateModal.className = 'fs-modal-overlay';
  fsGateModal.innerHTML = `
    <div class="fs-modal-card" role="dialog" aria-modal="true">
      <div class="fs-modal-icon">🖥️</div>
      <h2 class="fs-modal-title">Chế độ Toàn Màn Hình</h2>
      <p class="fs-modal-desc">Bài làm yêu cầu hiển thị toàn màn hình để chống gian lận. <strong>Không được thoát toàn màn hình hoặc đổi tab quá 5 giây</strong>, nếu vi phạm bài thi sẽ lập tức kết thúc.</p>
      <button type="button" class="button primary fs-btn-action" id="fs-start-btn">Bật toàn màn hình và bắt đầu làm bài</button>
    </div>
  `;
  document.body.append(fsGateModal);

  const startBtn = fsGateModal.querySelector('#fs-start-btn');
  if (startBtn) {
    startBtn.addEventListener('click', async () => {
      await requestFullscreen();
      fsGatePassed = true;
      if (fsGateModal) {
        fsGateModal.remove();
        fsGateModal = null;
      }
    });
  }
}

function renderQuestion(question, editable, gameEnabled, questionIndex = 0, totalQuestions = 1) {
  const panel = make('section', undefined, 'panel question');
  const theme = question.game_theme || null;
  const gameQuestion = question.type === 'SINGLE_CHOICE' && theme === 'pirate' && !question.passage_text && !question.audio_url && question.skill !== 'LISTENING';
  const threeQuestion = question.type === 'SINGLE_CHOICE' && (theme === 'hurdle' || theme === 'archery' || theme === 'rocket') && !question.passage_text && !question.audio_url && question.skill !== 'LISTENING';
  panel.dataset.gameQuestion = String(gameQuestion);
  const field = make('fieldset');
  field.disabled = !editable;
  if (!gameQuestion && !threeQuestion) {
    const legend = make('legend');
    const promptText = question.type === 'STRESS_CHOICE' ? 'Chọn trọng âm chính của từ:' : question.prompt;
    legend.append(make('span', `Câu ${question.position}`, 'question-number'), document.createTextNode(' '));
    appendRichText(legend, promptText);
    field.append(legend);
    if (question.passage_text) {
      const passage = make('div');
      passage.append(make('h3', 'Nội dung bài đọc'), make('p', question.passage_text));
      panel.append(passage);
    }
    if (question.audio_url && question.type !== 'AUDIO') {
      const audioBox = make('div', undefined, 'question-media-wrap');
      audioBox.style.cssText = 'margin:12px 0 16px;padding:12px 14px;background:#f0f9ff;border:1px solid #bae6fd;border-radius:12px;display:flex;flex-direction:column;gap:8px;';
      const audioLabel = make('strong', '🎧 Nghe đoạn âm thanh:');
      audioLabel.style.cssText = 'font-size:14px;color:#0369a1;';
      const audio = document.createElement('audio');
      audio.controls = true;
      audio.preload = 'metadata';
      audio.src = question.audio_url;
      audio.style.cssText = 'width:100%;max-width:460px;';
      audioBox.append(audioLabel, audio);
      field.append(audioBox);
    }
    if (question.image_url) {
      const mediaBox = make('div', undefined, 'question-media-wrap');
      mediaBox.style.margin = '10px 0 16px 0';
      if (question.image_url.includes('_audio') || question.image_url.match(/\.(mp3|wav|ogg|m4a)($|\?)/i)) {
        const audio = document.createElement('audio');
        audio.controls = true;
        audio.preload = 'none';
        audio.src = question.image_url;
        audio.style.width = '100%';
        audio.style.maxWidth = '420px';
        mediaBox.append(audio);
      } else {
        const img = document.createElement('img');
        img.src = question.image_url;
        img.alt = `Hình minh họa câu ${question.position}`;
        img.className = 'question-illustration';
        img.loading = 'lazy';
        img.style.maxWidth = '100%';
        img.style.maxHeight = '360px';
        img.style.borderRadius = '8px';
        img.style.boxShadow = '0 2px 8px rgba(0,0,0,0.08)';
        img.style.display = 'block';
        mediaBox.append(img);
      }
      field.append(mediaBox);
    }
  }
  const state = {id: question.question_id, type: question.type, revision: question.response_revision, generation: 0, dirty: false, saving: false, error: false, conflict: false, panel, field, input: null, timer: null, issue: make('div'), questionIndex, totalQuestions};
  if (gameQuestion) {
    state.gameMode = true;
    state.gameReady = false;
    state.shot = question.shot || null;
    const host = make('div', undefined, 'pirate-host');
    host.textContent = 'Đang tải hoạt cảnh trò chơi…';
    field.append(host);
    createPirateGame({
      question,
      attemptId,
      csrfToken: csrf,
      editable,
      questionIndex,
      totalQuestions,
      useCheckEndpoint: true,
      allowPrevious: false,
      onPrevious: () => { if (!gameBusy()) showPracticeQuestion(questionIndex - 1); },
      onNext: () => showPracticeQuestion(questionIndex + 1),
      onFinish: () => doSubmit(false),
      onRecorded: receipt => {
        state.shot = receipt;
        state.feedback = {correct: receipt.correct, correct_option_ids: receipt.correct_option_ids || []};
        state.revision = receipt.response_revision;
        attemptRevision = Math.max(attemptRevision, receipt.attempt_revision);
        root.dataset.revision = String(attemptRevision);
        state.dirty = state.error = state.conflict = false;
        updateStatus();
      }
    }).then(game => {
      state.game = game;
      state.gameReady = game.ready;
      host.replaceChildren(game.element);
    }).catch(err => {
      console.error(err);
      host.textContent = 'Game chưa sẵn sàng. Em hãy liên hệ giáo viên.';
      const exit = make('a', '← Thoát', 'pirate-exit-btn');
      exit.href = '/student/';
      host.append(exit);
    });
  } else if (threeQuestion) {
    state.threeMode = true;
    const host = make('div', undefined, 'three-game-host');
    field.append(host);
    createThreeGame({
      theme,
      question,
      editable,
      questionIndex,
      totalQuestions,
      playCorrect: playCorrectSound,
      playWrong: playWrongSound,
      onNext: () => showPracticeQuestion(questionIndex + 1),
      onFinish: () => doSubmit(false),
      onCheck: async selectedOptionId => {
        const res = await fetch(`${api}responses/${encodeURIComponent(state.id)}/check/`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf},
          body: JSON.stringify({option_ids: [selectedOptionId], expected_revision: state.revision}),
        });
        if (!res.ok) {
          const payload = await res.json().catch(() => ({}));
          notify(payload.error?.message || 'Chưa kiểm tra được đáp án.', true);
          return null;
        }
        const payload = await res.json();
        state.revision = payload.data.response_revision;
        attemptRevision = Math.max(attemptRevision, payload.data.attempt_revision);
        root.dataset.revision = String(attemptRevision);
        state.feedback = payload.data.feedback;
        state.dirty = state.error = false;
        notify('');
        updateStatus();
        return payload.data.feedback;
      },
    }).then(game => {
      state.threeGame = game;
      host.replaceChildren(game.element);
      if (questionIndex === activeQuestion) game.setActive(true);
    });
  } else if (question.type === 'SINGLE_CHOICE' || question.type === 'MULTIPLE_CHOICE') {
    const optionLabels = new Map();
    for (const option of question.options) {
      const label = make('label', undefined, 'option');
      const input = make('input');
      input.type = question.type === 'SINGLE_CHOICE' ? 'radio' : 'checkbox';
      input.name = `question_${question.question_id}`;
      input.value = option.id;
      const optionSpan = make('span');
      appendRichText(optionSpan, option.content);
      label.append(input, optionSpan);
      field.append(label);
      optionLabels.set(option.id, label);
    }

    function applyInstantFeedback(selectedIds, correctIds, animate = false) {
      const correctSet = new Set(correctIds);
      const isCorrect = selectedIds.length > 0 && selectedIds.every(id => correctSet.has(id)) && (question.type === 'SINGLE_CHOICE' ? true : selectedIds.length === correctSet.size);

      for (const [optId, optLabel] of optionLabels) {
        optLabel.classList.remove('option--instant-correct', 'option--instant-wrong', 'option--instant-highlight-target');
        optLabel.querySelectorAll('.instant-feedback-badge').forEach(b => b.remove());
      }

      if (selectedIds.length === 0) return false;

      if (isCorrect) {
        for (const optId of selectedIds) {
          const optLabel = optionLabels.get(optId);
          if (optLabel) {
            optLabel.classList.add('option--instant-correct');
            const badge = make('span', '✓ Đúng', 'instant-feedback-badge badge--correct');
            optLabel.append(badge);
            if (animate) spawnConfetti(optLabel);
          }
        }
      } else {
        for (const optId of selectedIds) {
          const optLabel = optionLabels.get(optId);
          if (optLabel) {
            if (correctSet.has(optId)) {
              optLabel.classList.add('option--instant-correct');
            } else {
              optLabel.classList.add('option--instant-wrong');
              const badge = make('span', '✗ Sai', 'instant-feedback-badge badge--wrong');
              optLabel.append(badge);
              if (animate) triggerShake(optLabel);
            }
          }
        }
        for (const corrId of correctSet) {
          const corrLabel = optionLabels.get(corrId);
          if (corrLabel && !corrLabel.classList.contains('option--instant-correct')) {
            corrLabel.classList.add('option--instant-highlight-target');
            const badge = make('span', '★ Đáp án đúng', 'instant-feedback-badge badge--correct-target');
            corrLabel.append(badge);
          }
        }
      }
      return isCorrect;
    }

    state.renderFeedback = (fb, animate) => {
      const selectedIds = [...field.querySelectorAll('input:checked')].map(i => i.value);
      applyInstantFeedback(selectedIds, fb.correct_option_ids || [], animate);
    };

    field.addEventListener('change', () => changed(state));
  } else if (question.type === 'MATCH_IMAGE') {
    const instruction = make('p', 'Kéo hoặc chạm vào tranh và từ để nối.');
    const board = make('div', undefined, 'match-board');
    const lines = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    lines.classList.add('match-lines');
    lines.setAttribute('aria-hidden', 'true');
    const imageColumn = make('div', undefined, 'match-column match-images');
    const wordColumn = make('div', undefined, 'match-column match-words');
    const matchStatus = make('p', '', 'hint');
    matchStatus.setAttribute('aria-live', 'polite');
    board.append(lines, imageColumn, wordColumn);
    state.matches = new Map();
    let selected = null;
    let drag = null;
    const nodes = new Map();
    const removeButtons = new Map();
    const findDropTarget = (clientX, clientY, startNode) => {
      if (!startNode) return null;
      const x = Math.max(2, Math.min(window.innerWidth - 2, clientX));
      const y = Math.max(2, Math.min(window.innerHeight - 2, clientY));
      const target = document.elementFromPoint(x, y)?.closest('.match-node');
      if (target && board.contains(target) && target.dataset.kind !== startNode.dataset.kind) return target;
      return null;
    };
    const syncDragHighlight = () => {
      for (const node of nodes.values()) {
        node.classList.toggle('is-drag-source', Boolean(drag && drag.node === node));
        node.classList.toggle('is-drag-target', Boolean(drag && drag.hoverTarget === node));
      }
    };
    let autoScrollFrame = null;
    const stopAutoScroll = () => {
      if (autoScrollFrame !== null) {
        cancelAnimationFrame(autoScrollFrame);
        autoScrollFrame = null;
      }
    };
    const getAutoScrollDelta = clientY => {
      const edge = 90;
      const maxStep = 18;
      if (clientY < edge) {
        const ratio = Math.min(1, (edge - clientY) / edge);
        return -Math.max(4, Math.round(ratio * maxStep));
      }
      if (clientY > window.innerHeight - edge) {
        const ratio = Math.min(1, (clientY - (window.innerHeight - edge)) / edge);
        return Math.max(4, Math.round(ratio * maxStep));
      }
      return 0;
    };
    const tickAutoScroll = () => {
      autoScrollFrame = null;
      if (!drag || !drag.moved) return;
      const delta = getAutoScrollDelta(drag.y);
      if (!delta) return;
      const prevY = window.scrollY;
      window.scrollBy(0, delta);
      if (window.scrollY !== prevY) {
        drag.hoverTarget = findDropTarget(drag.x, drag.y, drag.node);
        syncDragHighlight();
        state.drawMatchLines();
      }
      autoScrollFrame = requestAnimationFrame(tickAutoScroll);
    };
    const addLine = (from, to, temporary = false, extraClass = '') => {
      const boardRect = board.getBoundingClientRect();
      const fromRect = from.getBoundingClientRect();
      const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      line.setAttribute('x1', String(fromRect.left + fromRect.width / 2 - boardRect.left));
      line.setAttribute('y1', String(fromRect.top + fromRect.height / 2 - boardRect.top));
      if (to instanceof Element) {
        const toRect = to.getBoundingClientRect();
        line.setAttribute('x2', String(toRect.left + toRect.width / 2 - boardRect.left));
        line.setAttribute('y2', String(toRect.top + toRect.height / 2 - boardRect.top));
      } else {
        line.setAttribute('x2', String(to.x - boardRect.left));
        line.setAttribute('y2', String(to.y - boardRect.top));
      }
      if (temporary) line.classList.add('match-line-pending');
      if (extraClass) line.classList.add(extraClass);
      lines.append(line);
    };
    state.drawMatchLines = () => {
      lines.replaceChildren();
      if (!board.getClientRects().length) return;
      for (const [imageId, wordId] of state.matches) {
        const image = nodes.get(`image:${imageId}`), word = nodes.get(`word:${wordId}`);
        if (image && word) {
          const lineClass = state.correctPairs ? (state.correctPairs.get(imageId) === wordId ? 'match-line-correct' : 'match-line-wrong') : '';
          addLine(image, word, false, lineClass);
        }
      }
      if (drag?.moved) addLine(drag.node, {x: drag.x, y: drag.y}, true);
    };
    state.updateMatchDisplay = () => {
      for (const [key, node] of nodes) node.setAttribute('aria-pressed', String(selected?.key === key));
      for (const [wordId, remove] of removeButtons) {
        const matched = [...state.matches.values()].includes(wordId);
        remove.hidden = !editable || !matched;
      }
      matchStatus.textContent = selected ? `Đã chọn ${selected.label}. Hãy chọn ${selected.kind === 'image' ? 'một từ' : 'một tranh'}.` : `Đã nối ${state.matches.size} / ${question.match_images.length} cặp.`;
      requestAnimationFrame(state.drawMatchLines);
    };
    function choose(node) {
      if (!editable || !node) return;
      const endpoint = {key: `${node.dataset.kind}:${node.dataset.id}`, kind: node.dataset.kind, id: node.dataset.id, label: node.dataset.label};
      if (!selected || selected.kind === endpoint.kind) {
        selected = selected?.key === endpoint.key ? null : endpoint;
      } else {
        const imageId = selected.kind === 'image' ? selected.id : endpoint.id;
        const wordId = selected.kind === 'word' ? selected.id : endpoint.id;
        for (const [existingImage, existingWord] of state.matches) if (existingWord === wordId) state.matches.delete(existingImage);
        state.matches.set(imageId, wordId);
        selected = null;
        changed(state);
      }
      state.updateMatchDisplay();
    }
    function setupNode(node, kind, id, label) {
      node.type = 'button';
      node.dataset.kind = kind;
      node.dataset.id = id;
      node.dataset.label = label;
      node.setAttribute('aria-label', label);
      node.setAttribute('aria-pressed', 'false');
      nodes.set(`${kind}:${id}`, node);
      node.addEventListener('click', event => { if (event.detail === 0) choose(node); });
      node.addEventListener('pointerdown', event => {
        if (!editable || event.button !== 0) return;
        event.preventDefault();
        node.focus();
        drag = {node, pointerId: event.pointerId, startX: event.clientX, startY: event.clientY, x: event.clientX, y: event.clientY, moved: false, hoverTarget: null};
        node.setPointerCapture(event.pointerId);
        syncDragHighlight();
      });
      node.addEventListener('pointermove', event => {
        if (!drag || drag.pointerId !== event.pointerId) return;
        drag.x = event.clientX; drag.y = event.clientY;
        drag.hoverTarget = findDropTarget(event.clientX, event.clientY, drag.node);
        drag.moved = drag.moved || Boolean(drag.hoverTarget) || Math.hypot(drag.x - drag.startX, drag.y - drag.startY) > 8;
        syncDragHighlight();
        state.drawMatchLines();
        if (drag.moved && getAutoScrollDelta(drag.y) !== 0 && autoScrollFrame === null) {
          autoScrollFrame = requestAnimationFrame(tickAutoScroll);
        } else if (!getAutoScrollDelta(drag.y)) {
          stopAutoScroll();
        }
      });
      node.addEventListener('pointerup', event => {
        if (!drag || drag.pointerId !== event.pointerId) return;
        const wasDrag = drag.moved;
        const start = drag.node;
        const target = drag.hoverTarget || findDropTarget(event.clientX, event.clientY, start);
        drag = null;
        stopAutoScroll();
        syncDragHighlight();
        state.drawMatchLines();
        if (wasDrag && target) {
          selected = {key: `${start.dataset.kind}:${start.dataset.id}`, kind: start.dataset.kind, id: start.dataset.id, label: start.dataset.label};
          choose(target);
        } else if (!wasDrag) choose(start);
      });
      node.addEventListener('pointercancel', () => {
        drag = null;
        stopAutoScroll();
        syncDragHighlight();
        state.drawMatchLines();
      });
    }
    question.match_images.forEach((image, index) => {
      const node = make('button', undefined, 'match-node match-image-node');
      const picture = make('img');
      picture.src = image.url;
      picture.alt = '';
      picture.loading = 'lazy';
      picture.width = 180; picture.height = 180;
      node.append(picture);
      setupNode(node, 'image', image.id, `Tranh ${index + 1}`);
      imageColumn.append(node);
    });
    question.match_words.forEach(word => {
      const node = make('button', word.text, 'match-node match-word-node');
      setupNode(node, 'word', word.id, word.text);
      const row = make('div', undefined, 'match-word-row');
      const remove = make('button', '×', 'match-remove');
      remove.type = 'button';
      remove.hidden = true;
      remove.setAttribute('aria-label', `Bỏ nối từ ${word.text}`);
      remove.addEventListener('click', () => {
        for (const [imageId, wordId] of state.matches) {
          if (wordId === word.id) state.matches.delete(imageId);
        }
        selected = null;
        changed(state);
        state.updateMatchDisplay();
      });
      removeButtons.set(word.id, remove);
      row.append(node, remove);
      wordColumn.append(row);
    });
    if (globalThis.ResizeObserver) new ResizeObserver(() => state.drawMatchLines()).observe(board);
    window.addEventListener('resize', state.drawMatchLines);
    const wordTextById = new Map(question.match_words.map(w => [w.id, w.text]));
    state.renderFeedback = (fb, animate) => {
      state.correctPairs = new Map((fb.correct_pairs || []).map(p => [p.image_id, p.word_id]));
      for (const image of question.match_images) {
        const node = nodes.get(`image:${image.id}`);
        if (!node) continue;
        node.classList.remove('option--instant-correct', 'option--instant-wrong');
        node.querySelectorAll('.instant-feedback-badge').forEach(b => b.remove());
        const chosenWordId = state.matches.get(image.id);
        const correctWordId = state.correctPairs.get(image.id);
        if (chosenWordId && chosenWordId === correctWordId) {
          node.classList.add('option--instant-correct');
          if (animate) spawnConfetti(node);
        } else {
          node.classList.add('option--instant-wrong');
          const correctText = wordTextById.get(correctWordId);
          if (correctText) {
            node.append(make('span', `★ ${correctText}`, 'instant-feedback-badge badge--correct-target'));
          }
        }
      }
      state.drawMatchLines();
    };
    field.append(instruction, board, matchStatus);
  } else if (question.type === 'STRESS_CHOICE') {
    const syllableLabels = new Map();
    const block = make('div', undefined, 'stress-target-block');
    const wordLine = make('div', undefined, 'stress-word-line');
    const wordAnchor = make('div', undefined, 'stress-word-anchor');
    const syllables = make('div', undefined, 'stress-syllables');
    for (const option of question.options) {
      const label = make('label', undefined, 'stress-syllable');
      const input = make('input');
      input.type = 'radio';
      input.name = `question_${question.question_id}`;
      input.value = option.id;
      const optionSpan = make('span');
      appendRichText(optionSpan, option.content);
      label.append(input, optionSpan);
      syllables.append(label);
      syllableLabels.set(option.id, label);
    }
    const guide = make('div', undefined, 'stress-hand-guide');
    const handIcon = make('span', '👆', 'stress-hand-icon');
    handIcon.setAttribute('aria-hidden', 'true');
    guide.append(handIcon, make('span', 'Ấn vào đây để chọn vị trí trọng âm', 'stress-hand-text'));
    wordAnchor.append(syllables, guide);
    wordLine.append(wordAnchor);
    block.append(wordLine);
    field.append(block);

    function applyStressFeedback(selectedId, correctId, animate = false) {
      if (!correctId || !selectedId) return;
      for (const [sId, sLabel] of syllableLabels) {
        sLabel.classList.remove('option--instant-correct', 'option--instant-wrong', 'option--instant-highlight-target');
      }
      const chosenLabel = syllableLabels.get(selectedId);
      if (selectedId === correctId) {
        if (chosenLabel) {
          chosenLabel.classList.add('option--instant-correct');
          if (animate) spawnConfetti(chosenLabel);
        }
      } else {
        if (chosenLabel) {
          chosenLabel.classList.add('option--instant-wrong');
          if (animate) triggerShake(chosenLabel);
        }
        const correctLabel = syllableLabels.get(correctId);
        if (correctLabel) {
          correctLabel.classList.add('option--instant-highlight-target');
        }
      }
    }

    state.renderFeedback = (fb, animate) => {
      const checked = field.querySelector('input:checked');
      const correctId = (fb.correct_option_ids || [])[0];
      if (checked && correctId) applyStressFeedback(checked.value, correctId, animate);
    };

    field.addEventListener('change', () => changed(state));
  } else if (question.type === 'WORD_ORDER') {
    const instruction = make('p', 'Kéo hoặc chạm vào các từ để xếp câu.');
    const answer = make('div', undefined, 'word-answer');
    const bank = make('div', undefined, 'word-bank');
    answer.setAttribute('aria-label', 'Câu em đang sắp xếp');
    bank.setAttribute('aria-label', 'Các từ để chọn');
    state.answer = answer;
    state.bank = bank;
    let dragged = null;
    let preview = null;
    const clearPreview = () => { preview?.remove(); preview = null; };
    const showPreview = (tile, zone, x, y) => {
      if (!editable || !tile || !zone || !field.contains(zone)) { clearPreview(); return; }
      if (!preview) {
        preview = make('span', tile.textContent, 'word-tile-preview');
        preview.setAttribute('aria-hidden', 'true');
        const rect = tile.getBoundingClientRect();
        preview.style.width = `${rect.width}px`;
        preview.style.minHeight = `${rect.height}px`;
      }
      const tiles = [...zone.querySelectorAll(':scope > .word-tile')].filter(item => item !== tile);
      if (!tiles.length) { zone.append(preview); return; }
      const positions = tiles.map(item => ({item, rect: item.getBoundingClientRect()}));
      const nearest = positions.reduce((best, pos) =>
        Math.abs(y - (pos.rect.top + pos.rect.bottom) / 2) < Math.abs(y - (best.rect.top + best.rect.bottom) / 2) ? pos : best);
      const row = positions.filter(pos => Math.abs((pos.rect.top + pos.rect.bottom) / 2 - (nearest.rect.top + nearest.rect.bottom) / 2) < 8);
      const before = row.find(pos => x < (pos.rect.left + pos.rect.right) / 2);
      const lastIndex = tiles.indexOf(row[row.length - 1].item);
      zone.insertBefore(preview, before ? before.item : (tiles[lastIndex + 1] || null));
    };
    const commitPreview = (tile, zone) => {
      if (!editable || !tile || !preview || preview.parentElement !== zone) { clearPreview(); return; }
      zone.insertBefore(tile, preview);
      clearPreview();
      changed(state);
    };
    const zoneAt = (x, y) => document.elementFromPoint(x, y)?.closest('.word-answer, .word-bank');
    for (const option of question.options) {
      const tile = make('button', option.content, 'word-tile');
      tile.type = 'button';
      tile.draggable = editable;
      tile.dataset.optionId = option.id;
      tile.addEventListener('click', () => {
        if (!editable) return;
        (answer.contains(tile) ? bank : answer).append(tile);
        changed(state);
      });
      tile.addEventListener('dragstart', event => { dragged = tile; event.dataTransfer.effectAllowed = 'move'; event.dataTransfer.setData('text/plain', option.id); });
      tile.addEventListener('dragend', () => { clearPreview(); dragged = null; });
      let touchStart = null;
      let touchMoved = false;
      tile.addEventListener('touchstart', event => { const t = event.touches[0]; touchStart = {x: t.clientX, y: t.clientY}; touchMoved = false; }, {passive: true});
      tile.addEventListener('touchmove', event => {
        if (!editable || !touchStart) return;
        const t = event.touches[0];
        if (!touchMoved && Math.hypot(t.clientX - touchStart.x, t.clientY - touchStart.y) <= 12) return;
        touchMoved = true;
        event.preventDefault();
        showPreview(tile, zoneAt(t.clientX, t.clientY), t.clientX, t.clientY);
      }, {passive: false});
      tile.addEventListener('touchend', event => {
        if (!touchStart) return;
        const t = event.changedTouches[0];
        const moved = touchMoved || Math.hypot(t.clientX - touchStart.x, t.clientY - touchStart.y) > 12;
        touchStart = null;
        if (!moved) return;
        event.preventDefault();
        const zone = zoneAt(t.clientX, t.clientY);
        showPreview(tile, zone, t.clientX, t.clientY);
        commitPreview(tile, zone);
      }, {passive: false});
      tile.addEventListener('touchcancel', () => { touchStart = null; clearPreview(); });
      bank.append(tile);
    }
    for (const zone of [answer, bank]) {
      zone.addEventListener('dragover', event => {
        if (!dragged) return;
        event.preventDefault();
        showPreview(dragged, zone, event.clientX, event.clientY);
      });
      zone.addEventListener('dragleave', event => {
        if (!zone.contains(event.relatedTarget)) clearPreview();
      });
      zone.addEventListener('drop', event => {
        event.preventDefault();
        showPreview(dragged, zone, event.clientX, event.clientY);
        commitPreview(dragged, zone);
        dragged = null;
      });
    }
    state.renderFeedback = (fb, animate) => {
      answer.classList.remove('word-answer--correct', 'word-answer--wrong');
      answer.classList.add(fb.correct ? 'word-answer--correct' : 'word-answer--wrong');
      if (fb.correct) {
        if (animate) spawnConfetti(answer);
      } else {
        addAnswerKey(state, fb.correct_answer);
      }
    };
    const answerRow = make('div', undefined, 'instant-answer-row');
    answerRow.append(answer);
    state.answerRow = answerRow;
    field.append(instruction, make('span', 'Câu của em', 'word-label'), answerRow, make('span', 'Các từ để chọn', 'word-label'), bank);
  } else if (question.type === 'SENTENCE_TRANSFORM') {
    const id = `answer-${question.question_id}`;
    const instruction = make('p', 'Viết lại câu hoàn chỉnh theo đúng yêu cầu biến đổi:');
    const label = make('label', 'Câu đã đổi của em:');
    label.htmlFor = id;
    const input = make('input');
    input.id = id;
    input.type = 'text';
    input.placeholder = 'Nhập câu đã chuyển đổi hoàn chỉnh của em vào đây...';
    input.maxLength = 2000;
    input.style.fontSize = '15px';
    input.style.padding = '10px 14px';
    input.style.width = '100%';
    input.addEventListener('input', () => changed(state));
    const answerRow = make('div', undefined, 'instant-answer-row');
    answerRow.append(input);
    state.answerRow = answerRow;
    state.renderFeedback = (fb, animate) => {
      input.classList.remove('input--instant-correct', 'input--instant-wrong');
      input.classList.add(fb.correct ? 'input--instant-correct' : 'input--instant-wrong');
      if (fb.correct) {
        if (animate) spawnConfetti(input);
      } else {
        addAnswerKey(state, fb.correct_answer);
      }
    };
    field.append(instruction, label, answerRow);
    state.input = input;
  } else if (question.type === 'WORD_FORM') {
    const id = `answer-${question.question_id}`;
    const instruction = make('p', 'Điền dạng đúng của từ trong ngoặc:');
    const label = make('label', 'Đáp án của em:');
    label.htmlFor = id;
    const input = make('input');
    input.id = id;
    input.type = 'text';
    input.placeholder = 'Nhập dạng đúng của từ...';
    input.maxLength = 200;
    input.autocomplete = 'off';
    input.style.fontSize = '16px';
    input.style.padding = '10px 14px';
    input.style.width = '100%';
    input.addEventListener('input', () => changed(state));
    const answerRow = make('div', undefined, 'instant-answer-row');
    answerRow.append(input);
    state.answerRow = answerRow;
    state.renderFeedback = (fb, animate) => {
      input.classList.remove('input--instant-correct', 'input--instant-wrong');
      input.classList.add(fb.correct ? 'input--instant-correct' : 'input--instant-wrong');
      if (fb.correct) {
        if (animate) spawnConfetti(input);
      } else {
        addAnswerKey(state, fb.correct_answer);
      }
    };
    field.append(instruction, label, answerRow);
    state.input = input;
  } else if (question.type === 'TEXT') {
    const id = `answer-${question.question_id}`;
    const label = make('label', 'Câu trả lời của em');
    label.htmlFor = id;
    const input = make('textarea');
    input.id = id;
    input.rows = 6;
    input.maxLength = 10000;
    input.addEventListener('input', () => changed(state));
    field.append(label, input);
    state.input = input;
  } else if (question.type === 'AUDIO') {
    const refText = (question.speaking_reference || '').trim();
    const box = make('div', undefined, 'speaking-question-box');
    box.style.cssText = 'display:flex;flex-direction:column;gap:12px;margin-top:8px;';
    if (refText) {
      const refCard = make('div');
      refCard.style.cssText = 'padding:14px 16px;background:#fffbeb;border:1px solid #fde68a;border-radius:12px;font-size:18px;font-weight:700;color:#78350f;';
      refCard.textContent = refText;
      box.append(refCard);
    }
    const listenRow = make('div');
    listenRow.style.cssText = 'display:flex;align-items:center;gap:10px;flex-wrap:wrap;';
    if (question.audio_url) {
      const sampleAudio = document.createElement('audio');
      sampleAudio.controls = true;
      sampleAudio.preload = 'metadata';
      sampleAudio.src = question.audio_url;
      sampleAudio.style.cssText = 'max-width:340px;height:38px;';
      const sampleLabel = make('span', '🔊 Nghe mẫu:');
      sampleLabel.style.cssText = 'font-size:14px;font-weight:600;color:#0369a1;';
      listenRow.append(sampleLabel, sampleAudio);
    } else if (refText && window.speechSynthesis) {
      const listenBtn = make('button', '🔊 Nghe mẫu', 'button secondary');
      listenBtn.type = 'button';
      listenBtn.addEventListener('click', () => {
        const utter = new SpeechSynthesisUtterance(refText);
        utter.lang = 'en-US';
        utter.rate = 0.85;
        speechSynthesis.cancel();
        speechSynthesis.speak(utter);
      });
      listenRow.append(listenBtn);
    }
    if (listenRow.childNodes.length) box.append(listenRow);

    const actions = make('div');
    actions.style.cssText = 'display:flex;gap:10px;flex-wrap:wrap;align-items:center;';
    const recBtn = make('button', '🎙️ Bắt đầu đọc', 'button primary');
    recBtn.type = 'button';
    const stopBtn = make('button', '⏹ Dừng ghi', 'button secondary');
    stopBtn.type = 'button';
    stopBtn.disabled = true;
    const gradeBtn = make('button', '✨ Chấm phát âm', 'button primary');
    gradeBtn.type = 'button';
    gradeBtn.disabled = true;
    const recStatus = make('p');
    recStatus.style.cssText = 'margin:0;font-size:14px;color:#475569;';
    recStatus.setAttribute('aria-live', 'polite');
    const previewAudio = document.createElement('audio');
    previewAudio.controls = true;
    previewAudio.hidden = true;
    previewAudio.style.cssText = 'max-width:360px;';
    const fbBox = make('div');
    fbBox.setAttribute('aria-live', 'polite');

    let recCtx = null, recStream = null, recProc = null, recSrc = null, recGain = null;
    let recChunks = [], recSamples = 0, recTimer = null, wavBlob = null, previewUrl = null;
    let speechRec = null, liveTranscript = '';

    const encodeWav16k = (inputSamples, sourceRate) => {
      const outCount = Math.floor(inputSamples.length * 16000 / sourceRate);
      if (sourceRate < 16000 || outCount < 1) throw new Error('Thiết bị không hỗ trợ ghi âm 16kHz.');
      const buf = new ArrayBuffer(44 + outCount * 2);
      const view = new DataView(buf);
      const wr = (at, txt) => [...txt].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
      wr(0, 'RIFF'); view.setUint32(4, 36 + outCount * 2, true); wr(8, 'WAVE');
      wr(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true);
      view.setUint16(22, 1, true); view.setUint32(24, 16000, true); view.setUint32(28, 32000, true);
      view.setUint16(32, 2, true); view.setUint16(34, 16, true); wr(36, 'data'); view.setUint32(40, outCount * 2, true);
      for (let i = 0; i < outCount; i++) {
        const b = Math.floor(i * sourceRate / 16000);
        const e = Math.max(b + 1, Math.floor((i + 1) * sourceRate / 16000));
        let sum = 0;
        for (let j = b; j < e; j++) sum += inputSamples[j];
        const v = Math.max(-1, Math.min(1, sum / (e - b)));
        view.setInt16(44 + i * 2, v < 0 ? Math.round(v * 32768) : Math.round(v * 32767), true);
      }
      return new Blob([buf], {type: 'audio/wav'});
    };

    const releaseRec = () => {
      clearTimeout(recTimer); recTimer = null;
      if (speechRec) { try { speechRec.stop(); } catch {} speechRec = null; }
      if (recProc) { recProc.onaudioprocess = null; recProc.disconnect(); recProc = null; }
      if (recSrc) { recSrc.disconnect(); recSrc = null; }
      if (recGain) { recGain.disconnect(); recGain = null; }
      if (recStream) { recStream.getTracks().forEach(t => t.stop()); recStream = null; }
      if (recCtx) { recCtx.close().catch(() => {}); recCtx = null; }
    };

    const stopRec = () => {
      if (!recCtx) return;
      const rate = recCtx.sampleRate;
      const joined = new Float32Array(recSamples);
      let pos = 0;
      for (const ch of recChunks) { joined.set(ch, pos); pos += ch.length; }
      releaseRec(); recChunks = []; recSamples = 0;
      recBtn.disabled = false; stopBtn.disabled = true;
      try {
        wavBlob = encodeWav16k(joined, rate);
        if (previewUrl) URL.revokeObjectURL(previewUrl);
        previewUrl = URL.createObjectURL(wavBlob);
        previewAudio.src = previewUrl;
        previewAudio.hidden = false;
        gradeBtn.disabled = false;
        recBtn.textContent = '🎙️ Ghi lại';
        recStatus.textContent = 'Đã ghi âm xong! Em bấm "Chấm phát âm" để xem điểm nhé.';
      } catch (err) {
        wavBlob = null; gradeBtn.disabled = true;
        recStatus.textContent = err.message || 'Không thể lưu bản ghi âm.';
      }
    };

    const renderSpeakingFeedback = fb => {
      fbBox.replaceChildren();
      if (!fb) return;
      const card = make('div');
      const ok = Boolean(fb.correct);
      card.style.cssText = `padding:14px 16px;border-radius:12px;border:1px solid ${ok ? '#86efac' : '#fde68a'};background:${ok ? '#f0fdf4' : '#fffbeb'};display:flex;flex-direction:column;gap:8px;`;
      const head = make('div');
      head.style.cssText = 'display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;';
      const scoreVal = fb.overall_score ?? 0;
      const badge = make('strong', `🎯 Điểm phát âm: ${scoreVal}/100 (${fb.points ?? 0}/${fb.max_points ?? question.max_points} điểm)`);
      badge.style.cssText = `font-size:15px;color:${ok ? '#15803d' : '#b45309'};`;
      const prov = make('span', fb.provider === 'gemini' ? 'Chấm bằng Gemini AI' : (fb.provider === 'azure' ? 'Chấm bằng Azure' : 'Chấm nhanh trình duyệt'));
      prov.style.cssText = 'font-size:12px;padding:2px 8px;border-radius:999px;background:#e2e8f0;color:#334155;';
      head.append(badge, prov);
      card.append(head);
      if (fb.feedback_vi) {
        const msg = make('p', fb.feedback_vi);
        msg.style.cssText = 'margin:0;font-size:14px;color:#1e293b;';
        card.append(msg);
      }
      if (Array.isArray(fb.words) && fb.words.length) {
        const wordsWrap = make('div');
        wordsWrap.style.cssText = 'display:flex;flex-wrap:wrap;gap:6px;margin-top:4px;';
        const th = fb.threshold ?? 75;
        for (const w of fb.words) {
          const weak = (w.score !== null && w.score < th) || w.error_type === 'Omission' || w.error_type === 'Mispronunciation';
          const chip = make('span', w.score !== null && w.score !== undefined ? `${w.word} (${w.score})` : w.word);
          chip.style.cssText = `padding:3px 8px;border-radius:8px;font-size:13px;font-weight:600;background:${weak ? '#fee2e2' : '#dcfce7'};color:${weak ? '#991b1b' : '#166534'};`;
          wordsWrap.append(chip);
        }
        card.append(wordsWrap);
      }
      fbBox.append(card);
    };

    recBtn.addEventListener('click', async () => {
      if (!navigator.mediaDevices?.getUserMedia || !(window.AudioContext || window.webkitAudioContext)) {
        recStatus.textContent = 'Trình duyệt chưa hỗ trợ ghi âm micro.';
        return;
      }
      recBtn.disabled = true; gradeBtn.disabled = true; liveTranscript = '';
      try {
        recStream = await navigator.mediaDevices.getUserMedia({audio: {channelCount: 1}});
        recCtx = new (window.AudioContext || window.webkitAudioContext)();
        if (recCtx.sampleRate < 16000) throw new Error('Thiết bị không hỗ trợ tần số ghi âm 16kHz.');
        recSrc = recCtx.createMediaStreamSource(recStream);
        recProc = recCtx.createScriptProcessor(4096, 1, 1);
        recGain = recCtx.createGain(); recGain.gain.value = 0;
        recChunks = []; recSamples = 0;
        recProc.onaudioprocess = ev => {
          const ch = ev.inputBuffer.getChannelData(0);
          const rem = Math.max(0, Math.floor(recCtx.sampleRate * 15) - recSamples);
          const part = ch.slice(0, rem);
          recChunks.push(part); recSamples += part.length;
          if (rem <= ch.length) stopRec();
        };
        recSrc.connect(recProc); recProc.connect(recGain); recGain.connect(recCtx.destination);
        await recCtx.resume();
        const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (SR) {
          try {
            speechRec = new SR();
            speechRec.lang = 'en-US';
            speechRec.continuous = true;
            speechRec.interimResults = false;
            speechRec.onresult = ev => {
              const parts = [];
              for (let i = 0; i < ev.results.length; i++) parts.push(ev.results[i][0].transcript);
              liveTranscript = parts.join(' ').trim();
            };
            speechRec.start();
          } catch {}
        }
        stopBtn.disabled = false;
        recStatus.textContent = '🔴 Đang ghi âm… Em hãy đọc to câu tiếng Anh (tối đa 15 giây).';
        recTimer = setTimeout(stopRec, 15000);
      } catch (err) {
        releaseRec(); recBtn.disabled = false; stopBtn.disabled = true;
        recStatus.textContent = err.message || 'Không thể mở micro. Em hãy cho phép quyền micro trên trình duyệt.';
      }
    });
    stopBtn.addEventListener('click', stopRec);
    window.addEventListener('pagehide', releaseRec);

    gradeBtn.addEventListener('click', async () => {
      if (!wavBlob && !liveTranscript) { recStatus.textContent = 'Em hãy ghi âm trước khi chấm nhé.'; return; }
      recBtn.disabled = true; gradeBtn.disabled = true;
      recStatus.textContent = '⏳ Đang chấm phát âm…';
      const fd = new FormData();
      if (wavBlob) fd.set('audio', wavBlob, 'speaking.wav');
      if (liveTranscript) fd.set('transcript', liveTranscript);
      try {
        const res = await fetch(`${api}responses/${encodeURIComponent(state.id)}/speak/`, {
          method: 'POST', credentials: 'same-origin', headers: {'X-CSRFToken': csrf}, body: fd,
        });
        const body = await res.json();
        if (!res.ok) throw new Error(body.error?.message || 'Chưa thể chấm phát âm.');
        state.revision = body.data.response_revision;
        attemptRevision = Math.max(attemptRevision, body.data.attempt_revision);
        root.dataset.revision = String(attemptRevision);
        state.feedback = body.data.feedback;
        renderSpeakingFeedback(state.feedback);
        recStatus.textContent = 'Đã chấm xong! Em có thể ghi lại hoặc bấm Câu tiếp.';
        updateStatus();
      } catch (err) {
        recStatus.textContent = err.message || 'Chưa thể chấm phát âm.';
      } finally {
        recBtn.disabled = false;
        gradeBtn.disabled = !wavBlob && !liveTranscript;
      }
    });

    if (editable) actions.append(recBtn, stopBtn, gradeBtn);
    box.append(actions, recStatus, previewAudio, fbBox);
    field.append(box);
    state.renderFeedback = fb => renderSpeakingFeedback(fb);
    if (question.feedback) {
      state.feedback = question.feedback;
      renderSpeakingFeedback(question.feedback);
    }
  } else {
    field.append(make('p', 'Dạng câu hỏi chưa được hỗ trợ.'));
  }
  panel.append(field);
  if (feedbackOn && editable && !gameQuestion && !threeQuestion && CHECKABLE.has(question.type)) {
    const actionBar = make('div', undefined, 'instant-action-bar');
    const checkBtn = make('button', 'Nộp', 'button primary instant-check-btn');
    checkBtn.type = 'button';
    checkBtn.addEventListener('click', () => checkAnswer(state));
    state.checkButton = checkBtn;
    state.actionBar = actionBar;
    actionBar.append(checkBtn);
    panel.append(actionBar);
  }
  panel.append(state.issue);
  states.set(state.id, state);
  if (state.type !== 'AUDIO') writeInput(state, question);
  if (question.feedback) showFeedback(state, question.feedback, false);
  return panel;
}

retry.addEventListener('click', () => {
  for (const state of states.values()) {
    if (state.error && !state.conflict) { state.error = false; save(state); }
  }
});
window.addEventListener('online', () => {
  if ([...states.values()].some(s => s.error)) notify('Đã có mạng. Em bấm “Thử lưu lại”.');
});
window.addEventListener('beforeunload', event => {
  if (pendingSubmission || [...states.values()].some(s => s.dirty || s.saving || s.conflict || s.game?.hasPending())) {
    event.preventDefault();
    event.returnValue = '';
  }
});

function startAttemptTimer(attempt) {
  const timerWrap = document.getElementById('exercise-timer');
  const displayEl = document.getElementById('timer-display');
  const fillEl = document.getElementById('timer-fill');
  if (!timerWrap || !displayEl || !fillEl || !attempt.expires_at || !attempt.started_at) return;
  const totalMs = Math.max(1000, Date.parse(attempt.expires_at) - Date.parse(attempt.started_at));
  const serverNowMs = attempt.server_now ? Date.parse(attempt.server_now) : Date.now();
  const clockOffset = Date.now() - serverNowMs;
  const expiresAtMs = Date.parse(attempt.expires_at);
  timerWrap.hidden = false;

  const tick = () => {
    const nowServer = Date.now() - clockOffset;
    const remainingMs = Math.max(0, expiresAtMs - nowServer);
    const totalSec = Math.ceil(remainingMs / 1000);
    const mins = Math.floor(totalSec / 60);
    const secs = totalSec % 60;
    displayEl.textContent = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
    const pct = Math.max(0, Math.min(100, (remainingMs / totalMs) * 100));
    fillEl.style.width = `${pct.toFixed(2)}%`;
    timerWrap.classList.toggle('is-warning', pct <= 25 && pct > 10);
    timerWrap.classList.toggle('is-danger', pct <= 10);
    if (remainingMs <= 0 && !autoSubmittingTimeout) {
      autoSubmittingTimeout = true;
      clearInterval(timerInterval);
      timerInterval = null;
      notify('Hết thời gian làm bài! Hệ thống đang tự động nộp bài...', true);
      doSubmit(true);
    }
  };
  tick();
  timerInterval = setInterval(tick, 250);
}

try {
  if (!attemptId) throw new Error('Không tìm thấy lượt làm bài. Em hãy quay lại danh sách bài tập.');
  const attempt = await fetchAttempt();
  feedbackOn = true;
  const editable = attempt.status === 'IN_PROGRESS';
  practiceEditable = editable;
  if (editable) {
    initFullscreenEnforcement();
    startAttemptTimer(attempt);
  }
  const isGame = attempt.questions.some(q => q.game_theme === 'pirate');
  practiceNavigation.append(submitButton);
  for (const [qIndex, question] of attempt.questions.entries()) {
    const qNode = renderQuestion(question, editable, isGame, qIndex, attempt.questions.length);
    if (qIndex !== 0) {
      qNode.hidden = true;
      qNode.style.setProperty('display', 'none', 'important');
    }
    container.append(qNode);
  }
  if (attempt.questions.length) {
    let startIdx = 0;
    if (editable) {
      const pendingIdx = [...states.values()].findIndex(s => (s.gameMode ? !s.shot && !s.feedback : !s.feedback));
      startIdx = pendingIdx < 0 ? attempt.questions.length - 1 : pendingIdx;
    }
    showPracticeQuestion(startIdx);
  }
  container.setAttribute('aria-busy', 'false');
  empty.hidden = attempt.questions.length !== 0;
  if (!editable) notify('Lượt làm này đã đóng, em chỉ có thể xem câu trả lời.');
  updateStatus();
} catch (err) {
  root.dataset.gameEnabled = 'false';
  document.body.classList.remove('is-pirate-game-mode');
  container.setAttribute('aria-busy', 'false');
  status.dataset.state = 'error';
  status.textContent = 'Không tải được';
  notify(err.message, true);
}


function lockAnswers(locked) {
  container.querySelectorAll('fieldset').forEach(field => { field.disabled = locked || field.dataset.checked === 'true'; });
}

function isBlank(state) {
  if (state.type === 'AUDIO') return !state.feedback;
  if (state.type === 'TEXT' || state.type === 'SENTENCE_TRANSFORM' || state.type === 'WORD_FORM') return !state.input.value.trim();
  if (state.gameMode) return !state.shot;
  if (state.type === 'WORD_ORDER') return !state.answer.querySelector(':scope > .word-tile');
  if (state.type === 'MATCH_IMAGE') return state.matches.size === 0;
  return !state.field.querySelector('input:checked');
}

async function flushSaves() {
  const deadline = Date.now() + 25000;
  for (const state of states.values()) {
    clearTimeout(state.timer);
    while (state.saving && Date.now() < deadline) await new Promise(resolve => setTimeout(resolve, 50));
    if (state.saving) throw new Error('Đang chờ lưu câu trả lời. Em thử nộp lại sau.');
    if (state.conflict) throw new Error('Em cần giải quyết câu trả lời bị thay đổi trước khi nộp.');
    if (state.dirty) { state.error = false; await save(state); }
    if (state.error || state.dirty || state.conflict) throw new Error('Có câu chưa lưu. Em kiểm tra và thử lại.');
  }
}

async function doSubmit(force = false) {
  if (submitting || (submitButton.disabled && !force)) return;
  if (gameBusy()) { notify('Hãy chờ game lưu lựa chọn hoặc kiểm tra hình ảnh.', true); return; }
  if (!force && !pendingSubmission) {
    const blank = [...states.values()].filter(isBlank).length;
    submitting = true;
    const confirmed = await window.sunnyDialog.confirm(blank
      ? `Em chưa hoàn thành toàn bộ bài tập (còn ${blank} câu chưa trả lời). Em có muốn nộp bài không? Sau khi nộp, em sẽ không thể sửa lại.`
      : 'Em sẽ không sửa được sau khi nộp. Nộp bài nhé?');
    submitting = false;
    if (!confirmed) return;
  }
  submitting = true;
  submitButton.disabled = true;
  lockAnswers(true);
  try {
    if (!pendingSubmission) {
      await flushVisibility();
      await flushSaves();
      if (!globalThis.crypto?.randomUUID) throw new Error('Trình duyệt chưa hỗ trợ nộp bài an toàn. Em hãy dùng trình duyệt mới hơn.');
      pendingSubmission = {key: crypto.randomUUID(), body: JSON.stringify({expected_attempt_revision: attemptRevision})};
    }
    status.textContent = 'Đang nộp…';
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 20000);
    let response;
    try {
      response = await fetch(`${api}submit/`, {
      method: 'POST', credentials: 'same-origin', signal: controller.signal,
      headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf, 'Idempotency-Key': pendingSubmission.key},
      body: pendingSubmission.body
      });
    } finally { clearTimeout(timeout); }
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      if ([400, 403, 404, 409, 422].includes(response.status)) {
        if (response.status === 409) requiresReload = true;
        pendingSubmission = null;
        lockAnswers(false);
      }
      throw new Error(requiresReload ? 'Bài đã thay đổi. Hãy tải lại trang và kiểm tra câu trả lời trước khi nộp.' : (payload.error?.message || 'Chưa xác nhận được bài đã nộp. Em hãy thử nộp lại.'));
    }
    if (!payload.data?.submitted_at) throw new Error('Chưa xác nhận được bài đã nộp. Em hãy thử nộp lại.');
    pendingSubmission = null;
    visibilityActive = false;
    practiceEditable = false;
    if (timerInterval) { clearInterval(timerInterval); timerInterval = null; }
    const timerWrap = document.getElementById('exercise-timer');
    if (timerWrap) timerWrap.hidden = true;
    for (const s of states.values()) s.threeGame?.setActive(false);
    cleanupFullscreen();
    try { sessionStorage.removeItem(visibilityKey); } catch {}
    status.textContent = 'Đã nộp';
    submitButton.hidden = true;
    retry.hidden = true;
    const submittedText = `Đã nộp lúc ${new Date(payload.data.submitted_at).toLocaleString('vi-VN')}.`;
    if (receipt && receiptText) {
      receiptText.textContent = submittedText;
      receipt.hidden = false;
      root.dataset.gameEnabled = 'false';
      document.body.classList.remove('is-pirate-game-mode');
      practiceNavigation.hidden = true;
      if (root.dataset.mode === 'PRACTICE') form.hidden = true;
    } else {
      notify(submittedText);
    }
    return;
  } catch (err) {
    if (!pendingSubmission) lockAnswers(false);
    notify(err.message || 'Chưa xác nhận được bài đã nộp. Em hãy thử nộp lại.', true);
    if (pendingSubmission) {
      submitButton.textContent = 'Thử nộp lại';
      status.textContent = 'Chưa xác nhận nộp';
    } else {
      submitButton.textContent = 'Nộp bài';
      updateStatus();
    }
  } finally {
    submitting = false;
    if (!submitButton.hidden) submitButton.disabled = requiresReload;
  }
}

submitButton.addEventListener('click', () => doSubmit(false));
