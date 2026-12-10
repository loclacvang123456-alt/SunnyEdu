/* Minimal Thomas Edison Telephone Speaking Stage with live word-by-word VFX */

function normalizeWord(text) {
  return (text || '').toLowerCase().replace(/[^a-z0-9']/g, '');
}

function tokenizeSentence(sentence) {
  const raw = (sentence || '').trim().split(/\s+/).filter(Boolean);
  return raw.map((display, index) => ({
    index,
    display,
    norm: normalizeWord(display),
  }));
}

function spawnWordSparkles(wordEl) {
  const colors = ['#22c55e', '#facc15', '#38bdf8', '#f97316', '#a855f7'];
  for (let i = 0; i < 7; i++) {
    const dot = document.createElement('span');
    dot.className = 'sp-sparkle';
    const angle = (Math.PI * 2 * i) / 7 + (Math.random() - 0.5) * 0.4;
    const dist = 26 + Math.random() * 24;
    dot.style.setProperty('--dx', `${Math.cos(angle) * dist}px`);
    dot.style.setProperty('--dy', `${Math.sin(angle) * dist - 10}px`);
    dot.style.background = colors[i % colors.length];
    wordEl.append(dot);
    setTimeout(() => dot.remove(), 680);
  }
}

function encodeWav16k(inputSamples, sourceRate) {
  const outCount = Math.floor((inputSamples.length * 16000) / sourceRate);
  if (sourceRate < 16000 || outCount < 1) {
    throw new Error('Thiết bị không hỗ trợ ghi âm 16kHz.');
  }
  const buf = new ArrayBuffer(44 + outCount * 2);
  const view = new DataView(buf);
  const wr = (at, txt) => [...txt].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  wr(0, 'RIFF'); view.setUint32(4, 36 + outCount * 2, true); wr(8, 'WAVE');
  wr(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true);
  view.setUint16(22, 1, true); view.setUint32(24, 16000, true); view.setUint32(28, 32000, true);
  view.setUint16(32, 2, true); view.setUint16(34, 16, true); wr(36, 'data'); view.setUint32(40, outCount * 2, true);
  for (let i = 0; i < outCount; i++) {
    const b = Math.floor((i * sourceRate) / 16000);
    const e = Math.max(b + 1, Math.floor(((i + 1) * sourceRate) / 16000));
    let sum = 0;
    for (let j = b; j < e; j++) sum += inputSamples[j];
    const v = Math.max(-1, Math.min(1, sum / (e - b)));
    view.setInt16(44 + i * 2, v < 0 ? Math.round(v * 32768) : Math.round(v * 32767), true);
  }
  return new Blob([buf], {type: 'audio/wav'});
}

function buildEdisonSvg() {
  return `
    <svg class="edison-svg" viewBox="0 0 220 230" role="img" aria-label="Thomas Edison đang cầm điện thoại lắng nghe">
      <defs>
        <radialGradient id="bulbGlow" cx="50%" cy="45%" r="55%">
          <stop offset="0%" stop-color="#fef08a"/>
          <stop offset="65%" stop-color="#facc15"/>
          <stop offset="100%" stop-color="#f59e0b" stop-opacity="0.2"/>
        </radialGradient>
      </defs>

      <!-- Floating Edison Lightbulb -->
      <g class="rig-bulb">
        <g class="bulb-rays" stroke="#f59e0b" stroke-width="3" stroke-linecap="round">
          <line x1="36" y1="12" x2="36" y2="2"/>
          <line x1="18" y1="22" x2="10" y2="15"/>
          <line x1="54" y1="22" x2="62" y2="15"/>
          <line x1="14" y1="40" x2="4" y2="40"/>
          <line x1="58" y1="40" x2="68" y2="40"/>
        </g>
        <circle cx="36" cy="36" r="17" fill="url(#bulbGlow)" stroke="#d97706" stroke-width="2"/>
        <path d="M31 40 Q36 28 41 40" fill="none" stroke="#b45309" stroke-width="2" stroke-linecap="round"/>
        <rect x="30" y="51" width="12" height="7" rx="2" fill="#78716c"/>
        <rect x="32" y="58" width="8" height="4" rx="2" fill="#57534e"/>
      </g>

      <!-- Left Arm (behind torso) -->
      <g class="rig-left-arm">
        <path d="M72 152 C48 164 42 188 52 206" fill="none" stroke="#334155" stroke-width="18" stroke-linecap="round"/>
        <circle cx="53" cy="208" r="9" fill="#fed7aa" stroke="#d97706" stroke-width="1.5"/>
      </g>

      <!-- Torso / Vintage Waistcoat -->
      <g class="rig-torso">
        <path d="M62 146 C62 134 150 134 150 146 L160 222 L52 222 Z" fill="#1e293b"/>
        <!-- White shirt collar + vintage bow tie -->
        <polygon points="90,140 122,140 106,176" fill="#ffffff"/>
        <path d="M97 152 L106 157 L97 162 Z M115 152 L106 157 L115 162 Z" fill="#b91c1c"/>
        <circle cx="106" cy="157" r="3.5" fill="#991b1b"/>
        <!-- Waistcoat buttons -->
        <circle cx="106" cy="186" r="2.8" fill="#fbbf24"/>
        <circle cx="106" cy="202" r="2.8" fill="#fbbf24"/>
      </g>

      <!-- Head (multi-part rigged) -->
      <g class="rig-head">
        <!-- Neck -->
        <rect x="96" y="122" width="20" height="22" rx="8" fill="#fdba74"/>
        <!-- Ears -->
        <circle cx="67" cy="88" r="9" fill="#fed7aa" stroke="#d97706" stroke-width="1.5"/>
        <circle cx="145" cy="88" r="9" fill="#fed7aa" stroke="#d97706" stroke-width="1.5"/>
        <!-- Face oval -->
        <ellipse cx="106" cy="86" rx="39" ry="44" fill="#fed7aa" stroke="#d97706" stroke-width="1.8"/>
        <!-- Classic Silver-White Thomas Edison Hair -->
        <path d="M66 82 C62 46 84 30 109 32 C136 33 150 50 146 82 C142 64 132 54 114 54 C96 54 88 46 80 58 C73 66 70 72 66 82 Z" fill="#e2e8f0" stroke="#94a3b8" stroke-width="1.6"/>
        <path d="M78 46 Q98 34 124 44" fill="none" stroke="#cbd5e1" stroke-width="2.5" stroke-linecap="round"/>

        <!-- Eyebrows -->
        <g class="face-idle">
          <path d="M82 72 Q91 68 98 72" fill="none" stroke="#64748b" stroke-width="3.2" stroke-linecap="round"/>
          <path d="M114 72 Q121 68 130 72" fill="none" stroke="#64748b" stroke-width="3.2" stroke-linecap="round"/>
        </g>
        <g class="face-listen">
          <path d="M82 69 Q91 64 98 69" fill="none" stroke="#64748b" stroke-width="3.2" stroke-linecap="round"/>
          <path d="M114 69 Q121 64 130 69" fill="none" stroke="#64748b" stroke-width="3.2" stroke-linecap="round"/>
        </g>
        <g class="face-happy">
          <path d="M81 67 Q91 61 99 67" fill="none" stroke="#475569" stroke-width="3.2" stroke-linecap="round"/>
          <path d="M113 67 Q121 61 131 67" fill="none" stroke="#475569" stroke-width="3.2" stroke-linecap="round"/>
        </g>
        <g class="face-sad">
          <path d="M82 74 Q90 69 98 67" fill="none" stroke="#64748b" stroke-width="3.2" stroke-linecap="round"/>
          <path d="M114 67 Q122 69 130 74" fill="none" stroke="#64748b" stroke-width="3.2" stroke-linecap="round"/>
        </g>

        <!-- Eyes (normal blinking) -->
        <g class="rig-eyes-normal">
          <circle cx="90" cy="84" r="4.5" fill="#1e293b"/>
          <circle cx="91.5" cy="82.5" r="1.5" fill="#ffffff"/>
          <circle cx="122" cy="84" r="4.5" fill="#1e293b"/>
          <circle cx="123.5" cy="82.5" r="1.5" fill="#ffffff"/>
        </g>
        <!-- Happy smiling eyes ^ ^ -->
        <g class="face-happy">
          <path d="M83 86 Q90 77 97 86" fill="none" stroke="#1e293b" stroke-width="3.2" stroke-linecap="round"/>
          <path d="M115 86 Q122 77 129 86" fill="none" stroke="#1e293b" stroke-width="3.2" stroke-linecap="round"/>
          <ellipse cx="79" cy="96" rx="6" ry="3.5" fill="#fb7185" opacity="0.45"/>
          <ellipse cx="133" cy="96" rx="6" ry="3.5" fill="#fb7185" opacity="0.45"/>
        </g>

        <!-- Nose -->
        <path d="M106 84 Q109 94 104 97" fill="none" stroke="#c2410c" stroke-width="2" stroke-linecap="round" opacity="0.7"/>

        <!-- Mouth expressions -->
        <path class="face-idle" d="M94 107 Q106 116 118 107" fill="none" stroke="#7c2d12" stroke-width="3" stroke-linecap="round"/>
        <ellipse class="face-listen" cx="106" cy="110" rx="5.5" ry="4" fill="#7c2d12"/>
        <path class="face-happy" d="M90 104 Q106 123 122 104 Z" fill="#dc2626" stroke="#7c2d12" stroke-width="2.2"/>
        <path class="face-sad" d="M94 115 Q106 105 118 115" fill="none" stroke="#7c2d12" stroke-width="3" stroke-linecap="round"/>
      </g>

      <!-- Right Arm holding Vintage Telephone Receiver to ear -->
      <g class="rig-right-arm">
        <path d="M148 156 C174 152 178 122 162 102" fill="none" stroke="#334155" stroke-width="18" stroke-linecap="round"/>
        <!-- Vintage Phone Receiver -->
        <path d="M148 76 C160 80 166 104 162 122" fill="none" stroke="#1c1917" stroke-width="11" stroke-linecap="round"/>
        <ellipse cx="147" cy="77" rx="9" ry="7" fill="#292524" stroke="#f59e0b" stroke-width="2"/>
        <ellipse cx="162" cy="122" rx="8" ry="6" fill="#292524" stroke="#f59e0b" stroke-width="2"/>
        <!-- Hand gripping phone -->
        <circle cx="161" cy="102" r="9.5" fill="#fed7aa" stroke="#d97706" stroke-width="1.5"/>
        <!-- Sound waves when listening -->
        <g class="rig-soundwaves" stroke="#f59e0b" stroke-width="2.6" fill="none" stroke-linecap="round">
          <path d="M174 72 Q184 82 174 92"/>
          <path d="M182 65 Q196 82 182 99"/>
        </g>
      </g>
    </svg>
  `;
}

export function createSpeakingStage({question, attemptId, apiBase, csrfToken, editable, onGraded, onGradingChange}) {
  const refText = (question.speaking_reference || question.prompt || '').trim();
  const tokens = tokenizeSentence(refText);

  const stage = document.createElement('div');
  stage.className = 'edison-stage';
  stage.dataset.mood = 'idle';

  // Top: Edison + Bubble Chat
  const hero = document.createElement('div');
  hero.className = 'edison-hero';

  const charWrap = document.createElement('div');
  charWrap.className = 'edison-character-wrap';
  charWrap.innerHTML = buildEdisonSvg();

  const bubble = document.createElement('div');
  bubble.className = 'edison-bubble';
  bubble.setAttribute('aria-live', 'polite');
  const scoreBadge = document.createElement('div');
  scoreBadge.className = 'edison-bubble-score';
  scoreBadge.hidden = true;
  const bubbleText = document.createElement('div');
  bubbleText.textContent = editable
    ? 'Chào em! Bấm nút micro rồi đọc to câu bên dưới cho bác Edison nghe nhé!'
    : 'Em hãy xem lại kết quả đọc của mình nhé!';
  const issuesBox = document.createElement('div');
  issuesBox.className = 'edison-issues';
  issuesBox.hidden = true;
  bubble.append(scoreBadge, bubbleText, issuesBox);

  hero.append(charWrap, bubble);

  // Middle: Frameless BIG BOLD Sentence (word-by-word spans + IPA underneath)
  const sentenceEl = document.createElement('div');
  sentenceEl.className = 'sp-sentence';
  const wordItems = tokens.map(tok => {
    const wrap = document.createElement('span');
    wrap.className = 'sp-word-wrap';
    const span = document.createElement('span');
    span.className = 'sp-word';
    span.textContent = tok.display;
    const ipaEl = document.createElement('span');
    ipaEl.className = 'sp-word-ipa';
    ipaEl.hidden = true;
    wrap.append(span, ipaEl);
    sentenceEl.append(wrap);
    return {tok, span, ipaEl};
  });
  const wordSpans = wordItems.map(item => item.span);

  // Bottom: Single Record / Stop-and-Grade button
  const MAX_ATTEMPTS = 3; // 1 lần đọc đầu + tối đa 2 lần đọc lại
  let attemptsUsed = Number(question.feedback?.attempts_used || 0);
  const micBtn = document.createElement('button');
  micBtn.type = 'button';
  micBtn.className = 'sp-mic-btn';
  if (!editable) micBtn.hidden = true;

  function syncMicButton() {
    if (!editable) return;
    const retriesLeft = Math.max(0, MAX_ATTEMPTS - attemptsUsed);
    if (attemptsUsed === 0) {
      micBtn.disabled = false;
      micBtn.textContent = '🎙️ Bắt đầu đọc';
    } else if (retriesLeft > 0) {
      micBtn.disabled = false;
      micBtn.textContent = `🎙️ Đọc lại (còn ${retriesLeft} lần)`;
    } else {
      micBtn.disabled = true;
      micBtn.textContent = 'Đã hết lượt đọc lại';
    }
  }
  syncMicButton();

  stage.append(hero, sentenceEl, micBtn);

  // Recording & Live Word-by-Word State
  let recording = false;
  let grading = false;
  let recCtx = null, recStream = null, recProc = null, recSrc = null, recGain = null;
  let recChunks = [], recSamples = 0, recTimer = null, autoSubmitTimer = null;
  let speechRec = null, liveTranscript = '';
  let liveCursor = 0, hasSpoken = false, lastVoiceAt = 0;

  function resetWordColors() {
    liveCursor = 0;
    issuesBox.hidden = true;
    issuesBox.replaceChildren();
    for (const item of wordItems) {
      item.span.classList.remove('is-correct', 'is-wrong');
      item.span.textContent = item.tok.display;
      item.ipaEl.hidden = true;
      item.ipaEl.classList.remove('is-visible');
      item.ipaEl.textContent = '';
    }
  }

  function applyLiveTranscript(transcript) {
    const spoken = (transcript || '').trim().split(/\s+/).map(normalizeWord).filter(Boolean);
    if (!spoken.length || !tokens.length) return;
    let cursor = 0;
    for (const spWord of spoken) {
      if (cursor >= tokens.length) break;
      // Direct match at current cursor
      if (tokens[cursor].norm === spWord) {
        if (!wordSpans[cursor].classList.contains('is-correct')) {
          wordSpans[cursor].classList.remove('is-wrong');
          wordSpans[cursor].classList.add('is-correct');
          spawnWordSparkles(wordSpans[cursor]);
        }
        cursor += 1;
        continue;
      }
      // Look ahead up to 2 words in case student skipped a word
      let foundAt = -1;
      for (let look = cursor + 1; look <= Math.min(tokens.length - 1, cursor + 2); look++) {
        if (tokens[look].norm === spWord) {
          foundAt = look;
          break;
        }
      }
      if (foundAt !== -1) {
        for (let k = cursor; k < foundAt; k++) {
          if (!wordSpans[k].classList.contains('is-correct')) {
            wordSpans[k].classList.add('is-wrong');
          }
        }
        if (!wordSpans[foundAt].classList.contains('is-correct')) {
          wordSpans[foundAt].classList.remove('is-wrong');
          wordSpans[foundAt].classList.add('is-correct');
          spawnWordSparkles(wordSpans[foundAt]);
        }
        cursor = foundAt + 1;
      } else if (spWord.length >= 2) {
        // Mismatched word at current position -> mark red immediately
        if (!wordSpans[cursor].classList.contains('is-correct')) {
          wordSpans[cursor].classList.add('is-wrong');
        }
      }
    }
    liveCursor = Math.max(liveCursor, cursor);
    hasSpoken = true;
    lastVoiceAt = Date.now();
    if (recording && !grading && tokens.length > 0 && liveCursor >= tokens.length && !autoSubmitTimer) {
      autoSubmitTimer = setTimeout(() => {
        autoSubmitTimer = null;
        if (recording && !grading) stopAndGrade();
      }, 750);
    }
  }

  function renderPartialWord(span, displayText, wrongPart) {
    const idx = wrongPart ? displayText.toLowerCase().lastIndexOf(wrongPart.toLowerCase()) : -1;
    if (idx === -1) {
      span.textContent = displayText;
      span.classList.add('is-wrong');
      return;
    }
    span.replaceChildren();
    const before = displayText.slice(0, idx);
    const bad = displayText.slice(idx, idx + wrongPart.length);
    const after = displayText.slice(idx + wrongPart.length);
    if (before) {
      const s = document.createElement('span');
      s.className = 'sp-part-ok';
      s.textContent = before;
      span.append(s);
    }
    const b = document.createElement('span');
    b.className = 'sp-part-bad';
    b.textContent = bad;
    span.append(b);
    if (after) {
      const s = document.createElement('span');
      s.className = 'sp-part-ok';
      s.textContent = after;
      span.append(s);
    }
  }

  function formatWordIpa(w) {
    if (w.ipa && w.ipa.trim()) {
      const raw = w.ipa.trim();
      return raw.startsWith('/') ? raw : `/${raw}/`;
    }
    if (Array.isArray(w.phonemes) && w.phonemes.length) {
      const joined = w.phonemes.map(p => p.ipa || '').filter(Boolean).join('');
      if (joined) return `/${joined}/`;
    }
    return '';
  }

  function applyFinalFeedback(fb, animate = true) {
    if (!fb) return;
    if (typeof fb.attempts_used === 'number') {
      attemptsUsed = fb.attempts_used;
    }
    const th = fb.threshold ?? 75;
    const words = Array.isArray(fb.words) ? fb.words : [];
    const collectedIssues = Array.isArray(fb.issues_vi) ? [...fb.issues_vi] : [];
    let wrongIndex = 0;

    for (let i = 0; i < wordItems.length; i++) {
      const {tok, span, ipaEl} = wordItems[i];
      span.classList.remove('is-correct', 'is-wrong');
      span.textContent = tok.display;
      ipaEl.hidden = true;
      ipaEl.classList.remove('is-visible');
      ipaEl.textContent = '';

      const w = words[i];
      if (!w) continue;
      const isWeak = (w.score !== null && w.score !== undefined && w.score < th)
        || w.error_type === 'Omission'
        || w.error_type === 'Mispronunciation'
        || Boolean(w.wrong_part);

      if (isWeak) {
        if (w.wrong_part) {
          renderPartialWord(span, tok.display, w.wrong_part);
        } else {
          span.classList.add('is-wrong');
        }
        const ipaText = formatWordIpa(w);
        if (ipaText) {
          ipaEl.textContent = ipaText;
          ipaEl.hidden = false;
          ipaEl.style.animationDelay = animate ? `${wrongIndex * 140}ms` : '0ms';
          ipaEl.classList.add('is-visible');
          wrongIndex += 1;
        }
        if (w.issue_vi && !collectedIssues.includes(w.issue_vi)) {
          collectedIssues.push(w.issue_vi);
        }
      } else {
        span.classList.add('is-correct');
        if (animate) spawnWordSparkles(span);
      }
    }

    const passed = Boolean(fb.correct);
    stage.dataset.mood = passed ? 'happy' : 'sad';
    scoreBadge.hidden = false;
    scoreBadge.textContent = `Điểm phát âm: ${fb.overall_score ?? 0}/100`;
    bubbleText.textContent = fb.feedback_vi || (passed
      ? 'Tuyệt vời! Em phát âm rất rõ ràng và tự tin!'
      : 'Cố lên em nhé! Hãy xem các chữ màu đỏ và phiên âm bên dưới rồi đọc lại nào.');

    issuesBox.replaceChildren();
    if (collectedIssues.length) {
      const title = document.createElement('strong');
      title.textContent = '⚠️ Chú ý lỗi đang mắc:';
      const ul = document.createElement('ul');
      for (const issue of collectedIssues.slice(0, 4)) {
        const li = document.createElement('li');
        li.textContent = issue;
        ul.append(li);
      }
      issuesBox.append(title, ul);
      issuesBox.hidden = false;
    } else {
      issuesBox.hidden = true;
    }
    syncMicButton();
  }

  function releaseRec() {
    clearTimeout(recTimer);
    recTimer = null;
    clearTimeout(autoSubmitTimer);
    autoSubmitTimer = null;
    if (speechRec) {
      try { speechRec.onresult = null; speechRec.stop(); } catch {}
      speechRec = null;
    }
    if (recProc) { recProc.onaudioprocess = null; recProc.disconnect(); recProc = null; }
    if (recSrc) { recSrc.disconnect(); recSrc = null; }
    if (recGain) { recGain.disconnect(); recGain = null; }
    if (recStream) { recStream.getTracks().forEach(t => t.stop()); recStream = null; }
    if (recCtx) { recCtx.close().catch(() => {}); recCtx = null; }
  }

  async function stopAndGrade() {
    if (!recording || grading) return;
    recording = false;
    grading = true;

    const rate = recCtx ? recCtx.sampleRate : 16000;
    const joined = new Float32Array(recSamples);
    let pos = 0;
    for (const ch of recChunks) { joined.set(ch, pos); pos += ch.length; }
    releaseRec();
    recChunks = [];
    recSamples = 0;

    // Lock entire UI while grading
    stage.classList.add('is-grading');
    stage.dataset.mood = 'grading';
    micBtn.classList.remove('is-recording');
    micBtn.disabled = true;
    micBtn.textContent = '⏳ Đang chấm...';
    scoreBadge.hidden = true;
    bubbleText.textContent = 'Để bác Edison nghe kỹ và chấm điểm cho em nhé...';
    onGradingChange?.(true);

    let wavBlob = null;
    try {
      if (joined.length > 0) wavBlob = encodeWav16k(joined, rate);
    } catch {
      wavBlob = null;
    }

    const fd = new FormData();
    if (wavBlob) fd.set('audio', wavBlob, 'speaking.wav');
    if (liveTranscript) fd.set('transcript', liveTranscript);

    try {
      const base = apiBase || `/api/v1/attempts/${encodeURIComponent(attemptId)}/`;
      const res = await fetch(`${base}responses/${encodeURIComponent(question.question_id)}/speak/`, {
        method: 'POST',
        credentials: 'same-origin',
        headers: {'X-CSRFToken': csrfToken},
        body: fd,
      });
      const body = await res.json();
      if (!res.ok) throw new Error(body.error?.message || 'Chưa thể chấm phát âm.');
      applyFinalFeedback(body.data.feedback, true);
      onGraded?.(body.data);
    } catch (err) {
      stage.dataset.mood = 'sad';
      scoreBadge.hidden = true;
      bubbleText.textContent = err.message || 'Bác chưa nghe rõ, em thử đọc lại nhé!';
    } finally {
      grading = false;
      stage.classList.remove('is-grading');
      syncMicButton();
      onGradingChange?.(false);
    }
  }

  async function startRecording() {
    if (recording || grading) return;
    if (!navigator.mediaDevices?.getUserMedia || !(window.AudioContext || window.webkitAudioContext)) {
      stage.dataset.mood = 'sad';
      bubbleText.textContent = 'Trình duyệt này chưa hỗ trợ ghi âm micro.';
      return;
    }
    resetWordColors();
    liveTranscript = '';
    scoreBadge.hidden = true;
    micBtn.disabled = true;
    try {
      recStream = await navigator.mediaDevices.getUserMedia({audio: {channelCount: 1}});
      recCtx = new (window.AudioContext || window.webkitAudioContext)();
      if (recCtx.sampleRate < 16000) throw new Error('Thiết bị không hỗ trợ ghi âm 16kHz.');
      recSrc = recCtx.createMediaStreamSource(recStream);
      recProc = recCtx.createScriptProcessor(4096, 1, 1);
      recGain = recCtx.createGain();
      recGain.gain.value = 0;
      recChunks = [];
      recSamples = 0;
      hasSpoken = false;
      lastVoiceAt = Date.now();
      recProc.onaudioprocess = ev => {
        const ch = ev.inputBuffer.getChannelData(0);
        const rem = Math.max(0, Math.floor(recCtx.sampleRate * 15) - recSamples);
        const part = ch.slice(0, rem);
        recChunks.push(part);
        recSamples += part.length;
        // Voice activity & silence detection: auto-stop & grade after 1.6s of silence once spoken
        let sumSq = 0;
        for (let i = 0; i < ch.length; i++) sumSq += ch[i] * ch[i];
        const rms = Math.sqrt(sumSq / Math.max(1, ch.length));
        const now = Date.now();
        if (rms > 0.018) {
          hasSpoken = true;
          lastVoiceAt = now;
        } else if (hasSpoken && (now - lastVoiceAt) >= 1600) {
          stopAndGrade();
          return;
        }
        if (rem <= ch.length) stopAndGrade();
      };
      recSrc.connect(recProc);
      recProc.connect(recGain);
      recGain.connect(recCtx.destination);
      await recCtx.resume();

      const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (SR) {
        try {
          speechRec = new SR();
          speechRec.lang = 'en-US';
          speechRec.continuous = true;
          speechRec.interimResults = true;
          speechRec.onresult = ev => {
            const parts = [];
            for (let i = 0; i < ev.results.length; i++) {
              parts.push(ev.results[i][0].transcript);
            }
            liveTranscript = parts.join(' ').trim();
            applyLiveTranscript(liveTranscript);
          };
          speechRec.start();
        } catch {}
      }

      recording = true;
      stage.dataset.mood = 'listening';
      bubbleText.textContent = 'Bác đang nghe em đọc đây! Đọc xong câu là bác tự chấm luôn nhé.';
      micBtn.disabled = false;
      micBtn.classList.add('is-recording');
      micBtn.textContent = '⏹ Dừng & Chấm';
      recTimer = setTimeout(stopAndGrade, 15000);
    } catch (err) {
      releaseRec();
      recording = false;
      micBtn.disabled = false;
      stage.dataset.mood = 'sad';
      bubbleText.textContent = err.message || 'Không mở được micro. Em hãy cho phép quyền micro nhé!';
    }
  }

  micBtn.addEventListener('click', () => {
    if (grading || attemptsUsed >= MAX_ATTEMPTS) return;
    if (recording) stopAndGrade();
    else startRecording();
  });

  window.addEventListener('pagehide', releaseRec);

  if (question.feedback) {
    applyFinalFeedback(question.feedback, false);
  }

  return {
    element: stage,
    renderFeedback: fb => applyFinalFeedback(fb, false),
  };
}
