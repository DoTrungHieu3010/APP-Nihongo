(function () {
  'use strict';

  const LOCAL_KEYS = {
    GUEST_SELECTED: 'nihongo_guest_selected_v3',
    GUEST_MASTERED: 'nihongo_guest_mastered_v3',
    GUEST_SRS: 'nihongo_guest_srs_v3',
    GUEST_NOTEBOOK: 'nihongo_guest_notebook_v3',
    OFFLINE_SNAPSHOT: 'nihongo_offline_snapshot_v3',
    OFFLINE_META: 'nihongo_offline_meta_v3',
    OFFLINE_QUEUE: 'nihongo_offline_queue_v3',
    REMINDER_LOCAL: 'nihongo_reminder_local_v3',
    REMINDER_LAST_FIRED: 'nihongo_reminder_fired_date_v3',
    AUDIO_SPEED: 'nihongo_audio_speed_v3',
    THEME: 'nihongo_theme_v3'
  };

  const PARTICLE_DICT = [
    { jp: 'は', romaji: 'wa (viết là ha)', meaning: 'trợ từ đánh dấu chủ đề của câu', note: 'Đứng sau chủ đề; viết bằng chữ は nhưng phát âm là wa.' },
    { jp: 'を', romaji: 'wo / o', meaning: 'trợ từ chỉ tân ngữ trực tiếp', note: 'Đặt ngay sau danh từ chịu tác động của động từ hành động.' },
    { jp: 'へ', romaji: 'e (viết là he)', meaning: 'trợ từ chỉ phương hướng di chuyển (đến)', note: 'Đi với động từ いきます (đi), きます (đến), かえります (về).' },
    { jp: 'に', romaji: 'ni', meaning: 'trợ từ chỉ thời điểm, đích đến hoặc mục đích', note: 'Dùng sau giờ cụ thể hoặc đích đến của chuyển động.' },
    { jp: 'で', romaji: 'de', meaning: 'trợ từ chỉ nơi diễn ra hành động hoặc phương tiện', note: 'Ví dụ: コンビニで かいます (mua ở cửa hàng tiện lợi).' },
    { jp: 'の', romaji: 'no', meaning: 'trợ từ sở hữu / nối hai danh từ (của)', note: 'Cấu trúc N1 の N2: N1 bổ nghĩa cho N2.' },
    { jp: 'と', romaji: 'to', meaning: 'trợ từ nối danh từ (và / cùng với)', note: 'Ví dụ: ともだちと いきます (đi cùng với bạn).' },
    { jp: 'が', romaji: 'ga', meaning: 'trợ từ chỉ chủ ngữ hoặc đối tượng sở thích', note: 'Thường đi với すき (thích), わかります (hiểu), あります (có).' },
    { jp: 'ので', romaji: 'node', meaning: 'liên từ chỉ lý do lịch sự (vì... nên...)', note: 'Nối mệnh đề nguyên nhân với mệnh đề kết quả một cách nhẹ nhàng, lịch sự.' },
    { jp: 'です', romaji: 'desu', meaning: 'đuôi câu khẳng định lịch sự (là / thì)', note: 'Đặt cuối câu danh từ hoặc tính từ để thể hiện sự lịch sự.' },
    { jp: 'か', romaji: 'ka', meaning: 'trợ từ nghi vấn cuối câu hỏi', note: 'Thêm sau です / ます để tạo câu hỏi lịch sự mà không cần đảo ngữ.' }
  ];

  const ROW_CONSONANT_LABELS = {
    a: 'a', ka: 'k', sa: 's', ta: 't', na: 'n',
    ha: 'h', ma: 'm', ya: 'y', ra: 'r', wa: 'w',
    ga: 'g', za: 'z', da: 'd', ba: 'b', pa: 'p',
    kya: 'ky', sha: 'sh', cha: 'ch', nya: 'ny', hya: 'hy',
    mya: 'my', rya: 'ry', gya: 'gy', ja: 'j', bya: 'by', pya: 'py'
  };

  const state = {
    user: null,
    todayDate: '',
    kanaCategories: [],
    kanaRows: [],
    kanaItems: [],
    kanaNotes: {},
    publicVocab: [],
    lessons: [],
    grammarExercises: [],
    speakingItems: [],
    badgeDefinitions: [],
    leaderboard: [],
    community: { totalUsers: 0, totalPublicVocab: 0, totalQuizAttempts: 0, recentQuizzes: [] },

    selectedIds: new Set(),
    masteredIds: new Set(),
    srsMap: {},
    notebook: [],
    completedLessons: new Set(),
    earnedBadges: [],
    studyDays: {},
    offlineQueue: [],

    // UI state
    activeTab: 'lessons',
    lessonHubMode: 'curriculum',
    selectorSource: 'hiragana',
    srsSubView: 'deck',
    fcDeckSource: 'selected',
    refSubView: 'vocab',
    vocabPage: 1,
    vocabPageSize: 8,
    chartScript: 'hiragana',
    activeSkillView: 'listening',
    audioSpeed: 1.0,
    pendingOpenVocabAfterAuth: false,
    syncSelectTimer: null,

    // Flashcard SRS
    fcDeck: [],
    fcIndex: 0,
    fcFlipped: false,
    fcShuffled: false,
    fcOnlyUnmastered: false,
    fcFrontMode: 'jp',
    fcAutoAudio: false,
    fcCompletedInSession: 0,

    // Interactive Exercises
    quizCountSetting: 10,
    quizTimerSetting: 0,
    quizActive: false,
    quizStartTimeMs: 0,
    quizQuestions: [],
    quizIndex: 0,
    quizScore: 0,
    quizStreak: 0,
    quizBestStreak: 0,
    quizMistakes: [], // [{ item, userChoice }]
    quizAnswered: false,
    quizTimerSec: 0,
    quizTimeLeft: 0,
    quizTimerInterval: null,

    // Matching
    matchingActive: false,
    matchingRounds: [],
    matchingRoundIdx: 0,
    matchingSelectedLeft: null,
    matchingSelectedRight: null,
    matchingMatchedIds: new Set(),
    matchingMistakesCount: 0,
    matchingTotalPairs: 0,

    // 4 Skills
    skillListenCurrent: null,
    skillListenCounter: 1,
    speakingIdx: 0,
    mediaRecorder: null,
    recordedChunks: [],
    speechRecognizer: null,
    readingLessonIdx: 0,
    readingCurrentToken: null,
    writingCharIdx: 0,
    writingGuideVisible: true,
    writingDictationItem: null
  };

  // ================= HELPERS =================
  function safeJsonParse(raw, fallback) {
    try {
      return raw ? JSON.parse(raw) : fallback;
    } catch (e) {
      return fallback;
    }
  }

  function formatNumberVi(num) {
    return Number(num || 0).toLocaleString('vi-VN');
  }

  function pad2(num) {
    return String(Math.max(0, Number(num) || 0)).padStart(2, '0');
  }

  async function apiFetch(url, options = {}) {
    const opts = {
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
      ...options
    };
    const res = await fetch(url, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || 'Lỗi kết nối máy chủ.');
    }
    return data;
  }

  function stripVietnameseTones(str) {
    return String(str || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/đ/g, 'd')
      .replace(/Đ/g, 'D')
      .toLowerCase()
      .trim();
  }

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function shuffleArray(arr) {
    const copy = [...arr];
    for (let i = copy.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [copy[i], copy[j]] = [copy[j], copy[i]];
    }
    return copy;
  }

  // Editorial Toast matched to Figma Node 3:51
  function showToast(message, options = {}) {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = 'editorial-toast';
    const eyebrow = options.eyebrow || 'THÔNG BÁO HỆ THỐNG';

    toast.innerHTML = `
      <div class="toast-head">
        <span class="toast-eyebrow">${escapeHtml(eyebrow)}</span>
        <button type="button" class="btn btn-ghost btn-xs toast-close-btn">Đóng</button>
      </div>
      <div class="toast-msg">${escapeHtml(message)}</div>
      ${
        options.actionLabel
          ? `<div><button type="button" class="btn btn-secondary btn-xs toast-act-btn">${escapeHtml(options.actionLabel)}</button></div>`
          : ''
      }
    `;

    toast.querySelector('.toast-close-btn').addEventListener('click', () => toast.remove());
    const actBtn = toast.querySelector('.toast-act-btn');
    if (actBtn && typeof options.onAction === 'function') {
      actBtn.addEventListener('click', () => {
        options.onAction();
        toast.remove();
      });
    }

    container.appendChild(toast);
    setTimeout(() => {
      if (toast.parentNode) toast.remove();
    }, 3400);
  }

  function handleNewBadgesNotification(newBadges) {
    if (!Array.isArray(newBadges) || newBadges.length === 0) return;
    newBadges.forEach((code) => {
      const def = state.badgeDefinitions.find((b) => b.code === code);
      if (def) {
        showToast(`Bạn vừa mở khoá huy hiệu "${def.title}" (Hạng ${def.tier}).`, {
          eyebrow: 'HUY HIỆU MỚI',
          actionLabel: 'Xem huy hiệu',
          onAction: () => switchTab('motivation')
        });
      }
    });
  }

  function speakJapanese(text, overrideRate = null) {
    if (!text || !('speechSynthesis' in window)) return;
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = 'ja-JP';
      const chosenRate = overrideRate !== null ? overrideRate : state.audioSpeed;
      utter.rate = Math.max(0.4, Math.min(1.5, Number(chosenRate) || 1.0));
      const voices = window.speechSynthesis.getVoices();
      const jpVoice = voices.find((v) => v.lang && v.lang.toLowerCase().startsWith('ja'));
      if (jpVoice) utter.voice = jpVoice;
      window.speechSynthesis.speak(utter);
    } catch (e) {}
  }

  // ================= SERVICE WORKER & OFFLINE =================
  function registerOfflineServiceWorker() {
    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {});
    }
  }

  function loadOfflineQueue() {
    state.offlineQueue = safeJsonParse(localStorage.getItem(LOCAL_KEYS.OFFLINE_QUEUE), []);
  }

  function pushOfflineAction(actionObj) {
    state.offlineQueue.push({ ...actionObj, ts: Date.now() });
    try {
      localStorage.setItem(LOCAL_KEYS.OFFLINE_QUEUE, JSON.stringify(state.offlineQueue));
    } catch (e) {}
    updateNetworkAndOfflineUI();
  }

  async function flushOfflineQueue() {
    if (!navigator.onLine) {
      showToast('Thiết bị đang ngoại tuyến. Sẽ tự động đồng bộ khi có mạng.', { eyebrow: 'CHẾ ĐỘ OFFLINE' });
      return;
    }
    if (!state.user || state.offlineQueue.length === 0) {
      const nowTime = new Date().toTimeString().slice(0, 5);
      const meta = safeJsonParse(localStorage.getItem(LOCAL_KEYS.OFFLINE_META), {}) || {};
      meta.syncTime = nowTime;
      localStorage.setItem(LOCAL_KEYS.OFFLINE_META, JSON.stringify(meta));
      updateNetworkAndOfflineUI();
      showToast('Dữ liệu học tập đã ở trạng thái đồng bộ mới nhất.', { eyebrow: 'ĐÃ ĐỒNG BỘ' });
      return;
    }
    const actionsToSend = [...state.offlineQueue];
    try {
      const res = await apiFetch('/api/offline/sync', {
        method: 'POST',
        body: JSON.stringify({ actions: actionsToSend })
      });
      state.offlineQueue = [];
      localStorage.setItem(LOCAL_KEYS.OFFLINE_QUEUE, '[]');
      const meta = safeJsonParse(localStorage.getItem(LOCAL_KEYS.OFFLINE_META), {}) || {};
      meta.syncTime = new Date().toTimeString().slice(0, 5);
      localStorage.setItem(LOCAL_KEYS.OFFLINE_META, JSON.stringify(meta));
      applyUserBundle(res);
      updateGlobalIndicators();
      updateNetworkAndOfflineUI();
      showToast('Đã đồng bộ toàn bộ lượt ôn ngoại tuyến lên máy chủ.', { eyebrow: 'ĐÃ ĐỒNG BỘ' });
    } catch (e) {}
  }

  async function downloadOfflinePackage() {
    try {
      const data = await apiFetch('/api/bootstrap', { method: 'GET' });
      const rawStr = JSON.stringify(data);
      localStorage.setItem(LOCAL_KEYS.OFFLINE_SNAPSHOT, rawStr);
      const nowTime = new Date().toTimeString().slice(0, 5);
      const totalItems = (data.kanaItems || []).length + (data.publicVocab || []).length;
      const meta = {
        syncTime: nowTime,
        itemCount: totalItems,
        lessonCount: (data.lessons || []).length,
        cleared: false
      };
      localStorage.setItem(LOCAL_KEYS.OFFLINE_META, JSON.stringify(meta));

      if ('caches' in window) {
        const cache = await caches.open('nihongo-offline-cache-v3');
        await cache.addAll(['/', '/static/css/styles.css', '/static/js/app.js', '/api/bootstrap']);
      }
      updateNetworkAndOfflineUI();
      showToast(`Đã lưu ${meta.lessonCount} bài học và ${totalItems} mục để học ngoại tuyến.`, {
        eyebrow: 'GÓI NGOẠI TUYẾN'
      });
    } catch (err) {
      showToast('Không thể cập nhật gói ngoại tuyến khi mất kết nối.', { eyebrow: 'LỖI KẾT NỐI' });
    }
  }

  async function clearOfflinePackage() {
    localStorage.removeItem(LOCAL_KEYS.OFFLINE_SNAPSHOT);
    localStorage.setItem(LOCAL_KEYS.OFFLINE_META, JSON.stringify({ cleared: true }));
    if ('caches' in window) {
      try {
        await caches.delete('nihongo-offline-cache-v3');
      } catch (e) {}
    }
    updateNetworkAndOfflineUI();
    showToast('Đã xoá gói dữ liệu ngoại tuyến trên trình duyệt.', { eyebrow: 'ĐÃ XOÁ GÓI' });
  }

  function updateNetworkAndOfflineUI() {
    const isOnline = navigator.onLine;
    const badge = document.getElementById('networkStatusBadge');
    badge.textContent = isOnline ? 'Trực tuyến' : 'Ngoại tuyến';
    badge.className = `tag-pill ${isOnline ? 'tag-success' : 'tag-warning'}`;

    const meta = safeJsonParse(localStorage.getItem(LOCAL_KEYS.OFFLINE_META), null);
    const totalCount = state.kanaItems.length + state.publicVocab.length;
    const readyPill = document.getElementById('offlineReadyPill');
    const sizeText = document.getElementById('offlinePackSizeText');
    const syncTimeText = document.getElementById('offlineSyncTimeText');
    const progBar = document.getElementById('offlinePackProgressBar');
    const statusText = document.getElementById('offlineQueueStatusText');

    if (meta && meta.cleared) {
      readyPill.textContent = 'CHƯA TẢI';
      readyPill.className = 'tag-pill tag-subtle';
      sizeText.textContent = '0 mục';
      syncTimeText.textContent = '--:--';
      progBar.style.width = '0%';
      statusText.textContent = `Chưa tải gói ngoại tuyến · Có ${state.offlineQueue.length} lượt ôn đang chờ đồng bộ.`;
    } else {
      readyPill.textContent = 'SẴN SÀNG';
      readyPill.className = 'tag-pill tag-success';
      sizeText.textContent = `${formatNumberVi((meta && meta.itemCount) || totalCount)} mục`;
      syncTimeText.textContent = (meta && meta.syncTime) || new Date().toTimeString().slice(0, 5);
      progBar.style.width = '100%';
      statusText.textContent = `Đã tải 3/3 phần · Có ${state.offlineQueue.length} lượt ôn đang chờ đồng bộ.`;
    }
  }

  // ================= BOOTSTRAP & STATE =================
  function loadLocalPreferences() {
    try {
      const savedTheme = localStorage.getItem(LOCAL_KEYS.THEME);
      if (savedTheme === 'dark' || savedTheme === 'light') {
        document.documentElement.setAttribute('data-theme', savedTheme);
      }
      const savedSpeed = parseFloat(localStorage.getItem(LOCAL_KEYS.AUDIO_SPEED) || '1');
      if (savedSpeed) {
        state.audioSpeed = savedSpeed;
        document.querySelectorAll('#speedSegmentedControl .seg-btn').forEach((btn) => {
          btn.classList.toggle('active', parseFloat(btn.dataset.speed) === savedSpeed);
        });
      }
    } catch (e) {}
    loadOfflineQueue();
  }

  function loadGuestLocalState() {
    state.masteredIds = new Set(safeJsonParse(localStorage.getItem(LOCAL_KEYS.GUEST_MASTERED), []));
    state.srsMap = safeJsonParse(localStorage.getItem(LOCAL_KEYS.GUEST_SRS), {});
    state.notebook = safeJsonParse(localStorage.getItem(LOCAL_KEYS.GUEST_NOTEBOOK), []);

    const rawSel = localStorage.getItem(LOCAL_KEYS.GUEST_SELECTED);
    if (rawSel !== null) {
      state.selectedIds = new Set(safeJsonParse(rawSel, []));
    } else {
      setDefaultStarterSelection();
    }
  }

  function setDefaultStarterSelection() {
    state.selectedIds.clear();
    state.kanaItems
      .filter((i) => i.script === 'hiragana' && (i.rowKey === 'a' || i.rowKey === 'ka'))
      .forEach((i) => state.selectedIds.add(i.id));
    persistSelected();
  }

  function applyUserBundle(data) {
    if (data.user !== undefined) state.user = data.user;
    if (Array.isArray(data.masteredIds)) state.masteredIds = new Set(data.masteredIds);
    if (data.srsMap) state.srsMap = data.srsMap;
    if (Array.isArray(data.notebook)) state.notebook = data.notebook;
    if (Array.isArray(data.completedLessons)) state.completedLessons = new Set(data.completedLessons);
    if (Array.isArray(data.earnedBadges)) state.earnedBadges = data.earnedBadges;
    if (data.studyDays) state.studyDays = data.studyDays;
    if (Array.isArray(data.leaderboard)) state.leaderboard = data.leaderboard;
    if (data.community) state.community = data.community;

    if (Array.isArray(data.selectedIds) && data.selectedIds.length > 0) {
      state.selectedIds = new Set(data.selectedIds);
    } else if (state.selectedIds.size === 0 && state.kanaItems.length > 0) {
      setDefaultStarterSelection();
    }
  }

  async function bootstrapApp() {
    loadLocalPreferences();
    registerOfflineServiceWorker();

    let data = null;
    try {
      data = await apiFetch('/api/bootstrap', { method: 'GET' });
      try {
        localStorage.setItem(LOCAL_KEYS.OFFLINE_SNAPSHOT, JSON.stringify(data));
        const existingMeta = safeJsonParse(localStorage.getItem(LOCAL_KEYS.OFFLINE_META), null);
        if (!existingMeta || !existingMeta.cleared) {
          localStorage.setItem(
            LOCAL_KEYS.OFFLINE_META,
            JSON.stringify({
              syncTime: new Date().toTimeString().slice(0, 5),
              itemCount: (data.kanaItems || []).length + (data.publicVocab || []).length,
              lessonCount: (data.lessons || []).length,
              cleared: false
            })
          );
        }
      } catch (e) {}
    } catch (err) {
      data = safeJsonParse(localStorage.getItem(LOCAL_KEYS.OFFLINE_SNAPSHOT), null);
      if (data) {
        showToast('Đang sử dụng gói dữ liệu ngoại tuyến đã lưu.', { eyebrow: 'CHẾ ĐỘ OFFLINE' });
      }
    }

    if (data) {
      state.todayDate = data.todayDate || new Date().toISOString().slice(0, 10);
      state.kanaCategories = data.kanaCategories || [];
      state.kanaRows = data.kanaRows || [];
      state.kanaItems = data.kanaItems || [];
      state.kanaNotes = data.kanaNotes || {};
      state.publicVocab = data.publicVocab || [];
      state.vocabTopics = data.vocabTopics || [];
      state.totalVocabCount = data.totalVocabCount || state.publicVocab.length;
      state.vocabPageCache = new Map();
      state.lessons = data.lessons || [];
      state.grammarExercises = data.grammarExercises || [];
      state.speakingItems = data.speakingItems || [];
      state.badgeDefinitions = data.badgeDefinitions || [];
      state.leaderboard = data.leaderboard || [];
      if (data.community) state.community = data.community;

      if (data.user) applyUserBundle(data);
      else loadGuestLocalState();
    }

    initReminderSettingsUI();
    updateGlobalIndicators();
    updateNetworkAndOfflineUI();
    renderLessonsTab();
    renderPublicQuizFeed();
    initReadingLessonSelect();
    initWritingCanvas();
    checkDailyReminderAndDueSrs();
  }

  let _itemMapCache = null;
  let _itemMapSig = '';

  function mergePublicVocabItems(items) {
    if (!Array.isArray(items) || !items.length) return;
    const map = getItemMap();
    let added = false;
    items.forEach((it) => {
      if (it && it.id && !map.has(it.id)) {
        state.publicVocab.push(it);
        map.set(it.id, it);
        added = true;
      }
    });
    if (added) _itemMapSig = `${state.kanaItems.length}:${state.publicVocab.length}`;
  }

  function getAllItems() {
    return [...state.kanaItems, ...state.publicVocab];
  }

  function getItemMap() {
    const sig = `${state.kanaItems.length}:${state.publicVocab.length}`;
    if (_itemMapCache && _itemMapSig === sig) return _itemMapCache;
    const map = new Map();
    state.kanaItems.forEach((item) => map.set(item.id, item));
    state.publicVocab.forEach((item) => map.set(item.id, item));
    _itemMapCache = map;
    _itemMapSig = sig;
    return map;
  }

  function getSelectedItems() {
    const map = getItemMap();
    const list = [];
    state.selectedIds.forEach((id) => {
      if (map.has(id)) list.push(map.get(id));
    });
    return list;
  }

  function getDueSrsItems() {
    const nowIso = new Date().toISOString();
    const map = getItemMap();
    const due = [];
    Object.values(state.srsMap).forEach((entry) => {
      if (entry && entry.nextReviewAt && entry.nextReviewAt <= nowIso && map.has(entry.itemId)) {
        due.push(map.get(entry.itemId));
      }
    });
    return due;
  }

  function getNotebookItems() {
    const map = getItemMap();
    return state.notebook
      .map((nb) => {
        const item = map.get(nb.itemId);
        return item ? { ...item, personalNote: nb.note, savedAt: nb.createdAt } : null;
      })
      .filter(Boolean);
  }

  function persistSelected() {
    const arr = [...state.selectedIds];
    if (!state.user) {
      try {
        localStorage.setItem(LOCAL_KEYS.GUEST_SELECTED, JSON.stringify(arr));
      } catch (e) {}
      return;
    }
    if (!navigator.onLine) return;
    clearTimeout(state.syncSelectTimer);
    state.syncSelectTimer = setTimeout(() => {
      apiFetch('/api/progress/selected', {
        method: 'PUT',
        body: JSON.stringify({ selectedIds: arr })
      }).catch(() => {});
    }, 350);
  }

  // ================= GLOBAL HEADER & INDICATORS =================
  function updateGlobalIndicators() {
    const map = getItemMap();
    state.selectedIds.forEach((id) => {
      if (!map.has(id)) state.selectedIds.delete(id);
    });

    const selectedItems = getSelectedItems();
    const dueItems = getDueSrsItems();

    document.getElementById('navSrsDueCount').textContent = String(dueItems.length);
    const heroDue = document.getElementById('heroSrsDueCount');
    if (heroDue) heroDue.textContent = String(dueItems.length);

    const hiraSel = selectedItems.filter((i) => i.type === 'kana' && i.script === 'hiragana').length;
    const kataSel = selectedItems.filter((i) => i.type === 'kana' && i.script === 'katakana').length;
    const vocabSel = selectedItems.filter((i) => i.type === 'vocab').length;
    document.getElementById('selectionSummaryLine').textContent =
      `Đang chọn ${selectedItems.length} mục (${hiraSel} Hiragana | ${kataSel} Katakana | ${vocabSel} Từ vựng)`;
    const selBar = document.getElementById('selectionBar');
    if (selBar) selBar.classList.toggle('hidden', selectedItems.length === 0);

    const streakVal = state.user ? state.user.currentStreak || 0 : 0;
    const xpVal = state.user ? state.user.xp || 0 : state.masteredIds.size * 3;
    document.getElementById('headerStreakCount').textContent = `Streak ${streakVal} ngày`;
    document.getElementById('headerXpCount').textContent = `${formatNumberVi(xpVal)} XP`;

    const guestBox = document.getElementById('guestAuthBox');
    const userBox = document.getElementById('userAuthBox');
    const adminLink = document.getElementById('adminNavLink');
    if (state.user) {
      guestBox.classList.add('hidden');
      userBox.classList.remove('hidden');
      document.getElementById('currentUserDisplay').textContent = state.user.displayName;
      if (adminLink) {
        adminLink.classList.toggle('hidden', state.user.role !== 'admin');
      }
    } else {
      guestBox.classList.remove('hidden');
      userBox.classList.add('hidden');
      if (adminLink) adminLink.classList.add('hidden');
    }

    document.getElementById('commVocabCount').textContent = formatNumberVi(state.publicVocab.length);
    document.getElementById('commUserCount').textContent = formatNumberVi(state.community.totalUsers || 0);
    document.getElementById('headerMasteredCount').textContent = formatNumberVi(state.masteredIds.size);

    const allHira = state.kanaItems.filter((i) => i.script === 'hiragana');
    const allKata = state.kanaItems.filter((i) => i.script === 'katakana');
    const mHira = allHira.filter((i) => state.masteredIds.has(i.id)).length;
    const mKata = allKata.filter((i) => state.masteredIds.has(i.id)).length;
    const mVocab = state.publicVocab.filter((i) => state.masteredIds.has(i.id)).length;

    document.getElementById('statHiraganaProgress').textContent = `${mHira}/${allHira.length}`;
    document.getElementById('statKatakanaProgress').textContent = `${mKata}/${allKata.length}`;
    document.getElementById('statVocabProgress').textContent = `${mVocab}/${formatNumberVi(state.publicVocab.length)}`;

    document.getElementById('barHiraganaFill').style.width = `${allHira.length ? Math.round((mHira / allHira.length) * 100) : 0}%`;
    document.getElementById('barKatakanaFill').style.width = `${allKata.length ? Math.round((mKata / allKata.length) * 100) : 0}%`;
    document.getElementById('barVocabFill').style.width = `${state.publicVocab.length ? Math.round((mVocab / state.publicVocab.length) * 100) : 0}%`;

    const currentTheme = document.documentElement.getAttribute('data-theme') || 'light';
    document.getElementById('themeToggleBtn').textContent =
      currentTheme === 'dark' ? 'Sáng' : 'Tối';
  }

  function initReminderSettingsUI() {
    let remTime = '20:30';
    if (state.user && state.user.reminderTime) {
      remTime = state.user.reminderTime;
    } else {
      const localRem = safeJsonParse(localStorage.getItem(LOCAL_KEYS.REMINDER_LOCAL), null);
      if (localRem && localRem.reminderTime) remTime = localRem.reminderTime;
    }
    document.getElementById('reminderTimeInput').value = remTime;
  }

  function checkDailyReminderAndDueSrs() {
    const dueCount = getDueSrsItems().length;
    const banner = document.getElementById('dailyReminderBanner');
    const textEl = document.getElementById('dailyReminderText');

    if (dueCount > 0) {
      textEl.textContent = `Bạn có ${dueCount} thẻ đến hạn. Dành 5 phút để giữ nhịp học.`;
      banner.classList.remove('hidden');
    }

    const localRem = safeJsonParse(localStorage.getItem(LOCAL_KEYS.REMINDER_LOCAL), null);
    const enabled = (state.user && state.user.reminderEnabled) || (localRem && localRem.reminderEnabled);
    if (!enabled) return;

    const targetTime = document.getElementById('reminderTimeInput').value || '20:30';
    const now = new Date();
    const hhmm = `${pad2(now.getHours())}:${pad2(now.getMinutes())}`;
    const todayKey = now.toISOString().slice(0, 10);
    const lastFired = localStorage.getItem(LOCAL_KEYS.REMINDER_LAST_FIRED);

    if (hhmm >= targetTime && lastFired !== todayKey) {
      localStorage.setItem(LOCAL_KEYS.REMINDER_LAST_FIRED, todayKey);
      const msg =
        dueCount > 0
          ? `Đã đến ${targetTime} — Bạn có ${dueCount} thẻ SRS đến hạn cần ôn.`
          : `Đã đến giờ học tiếng Nhật (${targetTime}). Hãy hoàn thành 1 phiên luyện để giữ Streak.`;
      textEl.textContent = msg;
      banner.classList.remove('hidden');
      if ('Notification' in window && Notification.permission === 'granted') {
        try {
          new Notification('NihonGo — Nhắc học hàng ngày', { body: msg });
        } catch (e) {}
      }
    }
  }

  // ================= QUICK DICTIONARY MODAL (Node 3:48) =================
  function findExactItemByJapanese(jpText) {
    const clean = String(jpText || '').replace(/[。、！？]/g, '').trim();
    return (
      state.publicVocab.find((v) => v.kana === clean || v.kanji === clean) ||
      state.kanaItems.find((k) => k.char === clean) ||
      null
    );
  }

  function openQuickLookup(initialToken = null, initialQuery = '') {
    const modal = document.getElementById('quickDictModal');
    const highlightBox = document.getElementById('quickDictSelectedWordBox');
    const selectedText = document.getElementById('quickDictSelectedText');
    const searchInput = document.getElementById('quickDictSearchInput');

    if (initialToken && initialToken.jp) {
      const cleanJp = initialToken.jp.replace(/[。、！？]/g, '').trim() || initialToken.jp;
      highlightBox.classList.remove('hidden');
      selectedText.textContent = cleanJp;
      searchInput.value = cleanJp;
      renderQuickDictSearchResults(cleanJp, initialToken);
    } else {
      highlightBox.classList.add('hidden');
      searchInput.value = initialQuery;
      renderQuickDictSearchResults(initialQuery, null);
    }

    modal.classList.remove('hidden');
    setTimeout(() => searchInput.focus(), 30);
  }

  function renderQuickDictSearchResults(rawQuery, exactTokenHint = null) {
    const container = document.getElementById('quickDictResultsList');
    const q = String(rawQuery || '').replace(/[。、！？]/g, '').trim().toLowerCase();
    const normQ = stripVietnameseTones(q);
    container.innerHTML = '';

    const results = [];
    if (exactTokenHint && exactTokenHint.jp) {
      const matched = findExactItemByJapanese(exactTokenHint.jp);
      results.push({
        jp: exactTokenHint.jp.replace(/[。、！？]/g, ''),
        meta: `${exactTokenHint.romaji || ''} · ${exactTokenHint.vi || ''}`,
        itemId: matched ? matched.id : null
      });
    }

    PARTICLE_DICT.forEach((p) => {
      if (!q || p.jp.includes(q) || p.romaji.toLowerCase().includes(q) || stripVietnameseTones(p.meaning).includes(normQ)) {
        if (!results.some((r) => r.jp === p.jp)) {
          results.push({ jp: p.jp, meta: `${p.romaji} · ${p.meaning}`, itemId: null });
        }
      }
    });

    state.publicVocab.forEach((v) => {
      if (
        !q ||
        v.kana.toLowerCase().includes(q) ||
        v.kanji.toLowerCase().includes(q) ||
        v.romaji.toLowerCase().includes(q) ||
        stripVietnameseTones(v.meaning).includes(normQ)
      ) {
        const displayJp = v.kanji || v.kana;
        if (!results.some((r) => r.itemId === v.id)) {
          results.push({
            jp: displayJp,
            speakText: v.kana,
            meta: `${v.romaji} · ${v.meaning} · ${v.topic}`,
            itemId: v.id
          });
        }
      }
    });

    state.kanaItems.forEach((k) => {
      if (!q || k.char.includes(q) || k.romaji.toLowerCase() === q) {
        results.push({
          jp: k.char,
          speakText: k.char,
          meta: `${k.romaji} · ${k.script === 'hiragana' ? 'Hiragana' : 'Katakana'} · VD: ${k.exampleJp} (${k.exampleVi})`,
          itemId: k.id
        });
      }
    });

    const slice = results.slice(0, 20);
    document.getElementById('quickDictCountLabel').textContent = `${pad2(slice.length)} KẾT QUẢ`;

    if (slice.length === 0) {
      container.innerHTML = '<div style="padding:12px 0; font-size:13px; color:var(--muted);">Không tìm thấy mục phù hợp.</div>';
      return;
    }

    slice.forEach((entry) => {
      const row = document.createElement('div');
      row.className = 'mistake-review-row';
      row.innerHTML = `
        <div>
          <div style="font-family:var(--font-jp); font-size:20px; font-weight:700;">${escapeHtml(entry.jp)}</div>
          <div style="font-size:12px; color:var(--muted);">${escapeHtml(entry.meta)}</div>
        </div>
        <div class="row-actions">
          ${entry.itemId ? '<button type="button" class="btn btn-ghost btn-xs qd-save-btn">Lưu sổ tay</button>' : ''}
          <button type="button" class="btn btn-outline btn-xs qd-slow-btn">Nghe 0.75x</button>
        </div>
      `;
      row.querySelector('.qd-slow-btn').addEventListener('click', () => speakJapanese(entry.speakText || entry.jp, 0.75));
      const saveBtn = row.querySelector('.qd-save-btn');
      if (saveBtn && entry.itemId) {
        saveBtn.addEventListener('click', () => saveItemToNotebook(entry.itemId));
      }
      container.appendChild(row);
    });
  }

  // ================= TAB NAVIGATION =================
  function switchTab(tabName, options = {}) {
    if (state.quizActive && state.activeTab === 'exercises' && tabName !== 'exercises') {
      stopQuizTimer();
      state.quizActive = false;
    }

    state.activeTab = tabName;
    document.querySelectorAll('.subnav-tab').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.tab === tabName);
    });
    document.querySelectorAll('.mobile-nav-btn').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.tab === tabName);
    });
    document.querySelectorAll('.tab-panel').forEach((panel) => {
      panel.classList.toggle('active', panel.id === `tab-${tabName}`);
    });

    if (tabName === 'lessons') renderLessonsTab();
    else if (tabName === 'flashcard') {
      if (!options.preserveDeck) rebuildFlashcardDeck();
      renderFlashcardSection();
    } else if (tabName === 'exercises') showQuizSetup();
    else if (tabName === 'skills') renderActiveSkillView();
    else if (tabName === 'reference') renderReferenceTab();
    else if (tabName === 'motivation') renderMotivationTab();
  }

  // ================= TAB 1: BÀI HỌC & CHỌN TỪ (Nodes 3:28 & 3:29) =================
  function getItemsForLesson(lesson) {
    const f = lesson.itemFilter || {};
    const kana = state.kanaItems.filter(
      (k) => (!f.kanaScript || k.script === f.kanaScript) && (f.kanaRows || []).includes(k.rowKey)
    );
    const vocab = state.publicVocab.filter((v) => (f.vocabTopics || []).includes(v.topic));
    return [...kana, ...vocab];
  }

  function setLessonHubMode(mode) {
    state.lessonHubMode = mode;
    document.querySelectorAll('.lesson-mode-switch .seg-btn').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.hubMode === mode);
    });
    renderLessonsTab();
  }

  function renderLessonsTab() {
    const isCurriculum = state.lessonHubMode === 'curriculum';
    document.getElementById('lessonsRoadmapView').classList.toggle('hidden', !isCurriculum);
    document.getElementById('customSelectorWrapper').classList.toggle('hidden', isCurriculum);

    if (isCurriculum) renderCurriculumLessons();
    else renderCustomSelector();
  }

  function renderCurriculumLessons() {
    const container = document.getElementById('curriculumContainer');
    container.innerHTML = '';

    const nextLessonIdx = state.lessons.findIndex((l) => !state.completedLessons.has(l.id));
    const activeLessonNum = nextLessonIdx === -1 ? state.lessons.length : nextLessonIdx + 1;
    document.getElementById('heroJournalEyebrow').textContent =
      `NIHONGO JOURNAL   /   BÀI HỌC ${pad2(activeLessonNum || 1)}`;

    state.lessons.forEach((lesson, idx) => {
      const lessonItems = getItemsForLesson(lesson);
      const completed = state.completedLessons.has(lesson.id);
      const isCurrent = idx === (nextLessonIdx === -1 ? 0 : nextLessonIdx);

      let statusLabel = 'SẴN SÀNG';
      let statusClass = 'tag-subtle';
      if (completed) {
        statusLabel = 'ĐÃ HOÀN THÀNH';
        statusClass = 'tag-success';
      } else if (isCurrent) {
        statusLabel = 'ĐANG HỌC';
        statusClass = 'tag-success';
      }

      const firstLine = (lesson.dialogue && lesson.dialogue[0]) || { tokens: [], vi: '' };
      const sampleSentence = (firstLine.tokens || []).map((t) => t.jp).join('');

      const card = document.createElement('article');
      card.className = 'roadmap-card';
      card.innerHTML = `
        <span class="eyebrow-label">BÀI ${pad2(idx + 1)} / +${lesson.xpReward} XP</span>
        <h4 class="roadmap-card-title" style="margin:2px 0 0;">${escapeHtml(lesson.title)}</h4>
        <p class="screen-desc" style="margin:0; font-size:13px;">${escapeHtml(lesson.grammarPoint.content)}</p>
        <p style="margin:4px 0 6px; font-family:var(--font-jp); font-size:15px; font-weight:700; color:var(--text);">${escapeHtml(sampleSentence || firstLine.vi)}</p>
        <div class="roadmap-card-actions" style="margin-top:auto;">
          <button type="button" class="btn btn-primary btn-sm les-open-btn">${completed ? 'Ôn lại' : 'Học ngay'}</button>
          <button type="button" class="btn btn-ghost btn-xs les-pick-btn">Chọn từ</button>
          <button type="button" class="btn btn-ghost btn-xs les-done-btn hidden">Chi tiết</button>
        </div>
      `;

      card.querySelector('.les-open-btn').addEventListener('click', () => {
        state.selectedIds.clear();
        lessonItems.forEach((it) => state.selectedIds.add(it.id));
        persistSelected();
        updateGlobalIndicators();
        state.fcDeckSource = 'selected';
        document.getElementById('fcDeckSourceSelect').value = 'selected';
        switchTab('flashcard');
      });

      card.querySelector('.les-pick-btn').addEventListener('click', () => {
        state.selectedIds.clear();
        lessonItems.forEach((it) => state.selectedIds.add(it.id));
        persistSelected();
        updateGlobalIndicators();
        showToast(`Đã chọn ${lessonItems.length} mục từ "${lesson.title}".`, {
          eyebrow: 'ĐÃ CHỌN BỘ TỪ',
          actionLabel: 'Làm bài tập',
          onAction: () => switchTab('exercises')
        });
      });

      card.querySelector('.les-done-btn').addEventListener('click', async () => {
        if (!completed) {
          state.readingLessonIdx = idx;
          state.activeSkillView = 'reading';
          document.querySelectorAll('#fourSkillsNav .seg-btn').forEach((b) =>
            b.classList.toggle('active', b.dataset.skillView === 'reading')
          );
          switchTab('skills');
        }
        state.completedLessons.add(lesson.id);
        if (state.user && navigator.onLine) {
          try {
            const res = await apiFetch(`/api/lessons/${encodeURIComponent(lesson.id)}/complete`, { method: 'POST' });
            applyUserBundle(res);
            handleNewBadgesNotification(res.newBadges);
          } catch (e) {}
        }
        updateGlobalIndicators();
        renderCurriculumLessons();
      });

      container.appendChild(card);
    });
  }

  function renderCustomSelector() {
    const qContainer = document.getElementById('quickSelectGroup');
    qContainer.innerHTML = '';

    if (state.selectorSource === 'hiragana' || state.selectorSource === 'katakana') {
      const script = state.selectorSource;
      const scriptItems = state.kanaItems.filter((i) => i.script === script);
      [
        { label: 'Chọn 46 chữ cơ bản', cls: 'btn-secondary', fn: () => scriptItems.filter((i) => i.category === 'seion').forEach((i) => state.selectedIds.add(i.id)) },
        { label: 'Chọn Âm đục (25)', cls: 'btn-outline', fn: () => scriptItems.filter((i) => i.category === 'dakuon').forEach((i) => state.selectedIds.add(i.id)) },
        { label: 'Chọn Âm ghép (33)', cls: 'btn-outline', fn: () => scriptItems.filter((i) => i.category === 'yoon').forEach((i) => state.selectedIds.add(i.id)) },
        {
          label: 'Chọn chữ chưa thuộc',
          cls: 'btn-outline',
          fn: () => scriptItems.forEach((i) => (!state.masteredIds.has(i.id) ? state.selectedIds.add(i.id) : state.selectedIds.delete(i.id)))
        },
        { label: 'Bỏ chọn', cls: 'btn-ghost', fn: () => scriptItems.forEach((i) => state.selectedIds.delete(i.id)) }
      ].forEach((p) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = `btn ${p.cls} btn-sm`;
        btn.textContent = p.label;
        btn.addEventListener('click', () => {
          p.fn();
          persistSelected();
          updateGlobalIndicators();
          renderCustomSelector();
        });
        qContainer.appendChild(btn);
      });
    } else {
      [
        { label: 'Chọn tất cả từ vựng', cls: 'btn-secondary', fn: () => state.publicVocab.forEach((i) => state.selectedIds.add(i.id)) },
        {
          label: 'Chọn từ chưa thuộc',
          cls: 'btn-outline',
          fn: () => state.publicVocab.forEach((i) => (!state.masteredIds.has(i.id) ? state.selectedIds.add(i.id) : state.selectedIds.delete(i.id)))
        },
        { label: 'Bỏ chọn', cls: 'btn-ghost', fn: () => state.publicVocab.forEach((i) => state.selectedIds.delete(i.id)) }
      ].forEach((p) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = `btn ${p.cls} btn-sm`;
        btn.textContent = p.label;
        btn.addEventListener('click', () => {
          p.fn();
          persistSelected();
          updateGlobalIndicators();
          renderCustomSelector();
        });
        qContainer.appendChild(btn);
      });
    }

    const container = document.getElementById('selectorGroupsContainer');
    container.innerHTML = '';

    if (state.selectorSource === 'hiragana' || state.selectorSource === 'katakana') {
      const script = state.selectorSource;
      const catTitles = { seion: 'Âm cơ bản', dakuon: 'Âm đục', yoon: 'Âm ghép' };

      ['seion', 'dakuon', 'yoon'].forEach((catId) => {
        const catItems = state.kanaItems.filter((i) => i.script === script && i.category === catId);
        const selCount = catItems.filter((i) => state.selectedIds.has(i.id)).length;
        const allSel = catItems.length > 0 && selCount === catItems.length;
        const partSel = selCount > 0 && selCount < catItems.length;

        const box = document.createElement('div');
        box.className = `kana-group-box ${catId === 'yoon' ? 'full-span' : ''}`;

        const btnLabel = allSel ? 'Đã chọn cả nhóm' : partSel ? 'Chọn một phần' : catId === 'yoon' ? 'Chọn cả nhóm' : 'Chưa chọn';
        const btnClass = allSel ? 'btn-primary' : partSel ? 'btn-secondary' : 'btn-outline';

        box.innerHTML = `
          <div class="kana-group-head">
            <h3 class="kana-group-title">${catTitles[catId]}</h3>
            <button type="button" class="btn ${btnClass} btn-sm group-toggle-btn">${btnLabel}</button>
          </div>
          <hr class="hairline" />
        `;

        box.querySelector('.group-toggle-btn').addEventListener('click', () => {
          catItems.forEach((it) => (allSel ? state.selectedIds.delete(it.id) : state.selectedIds.add(it.id)));
          persistSelected();
          updateGlobalIndicators();
          renderCustomSelector();
        });

        if (catId === 'yoon') {
          const wrap = document.createElement('div');
          wrap.className = 'yoon-chips-wrap';
          catItems.forEach((item) => wrap.appendChild(createSelectableKanaChip(item)));
          box.appendChild(wrap);
        } else {
          const rowsStack = document.createElement('div');
          rowsStack.className = 'kana-rows-stack';
          state.kanaRows
            .filter((r) => r.category === catId)
            .forEach((row) => {
              const rowItems = catItems.filter((i) => i.rowKey === row.rowKey);
              const rowAll = rowItems.every((i) => state.selectedIds.has(i.id));
              const rowDiv = document.createElement('div');
              rowDiv.className = 'kana-chip-row';

              for (let slot = 0; slot < 5; slot++) {
                const it = rowItems.find((x) => x.slot === slot);
                if (it) {
                  rowDiv.appendChild(createSelectableKanaChip(it));
                } else {
                  const spacer = document.createElement('div');
                  rowDiv.appendChild(spacer);
                }
              }

              const rowBtn = document.createElement('button');
              rowBtn.type = 'button';
              rowBtn.className = `btn ${rowAll ? 'btn-secondary' : 'btn-ghost'} btn-xs`;
              rowBtn.textContent = `Hàng ${row.rowKey.toUpperCase()}`;
              rowBtn.title = 'Bấm để chọn / bỏ chọn cả hàng này';
              rowBtn.addEventListener('click', () => {
                rowItems.forEach((i) => (rowAll ? state.selectedIds.delete(i.id) : state.selectedIds.add(i.id)));
                persistSelected();
                updateGlobalIndicators();
                renderCustomSelector();
              });
              rowDiv.appendChild(rowBtn);
              rowsStack.appendChild(rowDiv);
            });
          box.appendChild(rowsStack);
        }

        container.appendChild(box);
      });
    } else {
      const topicsMap = new Map();
      state.publicVocab.forEach((item) => {
        if (!topicsMap.has(item.topic)) topicsMap.set(item.topic, []);
        topicsMap.get(item.topic).push(item);
      });

      topicsMap.forEach((items, topicName) => {
        const selCount = items.filter((i) => state.selectedIds.has(i.id)).length;
        const allSel = items.length > 0 && selCount === items.length;
        const partSel = selCount > 0 && selCount < items.length;

        const box = document.createElement('div');
        box.className = 'kana-group-box';
        box.innerHTML = `
          <div class="kana-group-head">
            <h3 class="kana-group-title">${escapeHtml(topicName)}</h3>
            <button type="button" class="btn ${allSel ? 'btn-primary' : partSel ? 'btn-secondary' : 'btn-outline'} btn-sm grp-v-btn">
              ${allSel ? 'Đã chọn nhóm' : partSel ? `${selCount}/${items.length} từ` : 'Chọn cả nhóm'}
            </button>
          </div>
          <hr class="hairline" />
          <div class="yoon-chips-wrap"></div>
        `;

        box.querySelector('.grp-v-btn').addEventListener('click', () => {
          items.forEach((i) => (allSel ? state.selectedIds.delete(i.id) : state.selectedIds.add(i.id)));
          persistSelected();
          updateGlobalIndicators();
          renderCustomSelector();
        });

        const wrap = box.querySelector('.yoon-chips-wrap');
        items.forEach((it) => wrap.appendChild(createSelectableVocabChip(it)));
        container.appendChild(box);
      });
    }
  }

  function createSelectableKanaChip(item) {
    const btn = document.createElement('button');
    btn.type = 'button';
    const isSel = state.selectedIds.has(item.id);
    const isMas = state.masteredIds.has(item.id);
    btn.className = `selectable-chip ${isSel ? 'is-selected' : isMas ? 'is-mastered' : ''}`;
    btn.innerHTML = `
      <span class="chip-char">${escapeHtml(item.char)}</span>
      <span class="chip-romaji">${escapeHtml(item.romaji)}</span>
    `;
    btn.addEventListener('click', () => {
      if (state.selectedIds.has(item.id)) state.selectedIds.delete(item.id);
      else state.selectedIds.add(item.id);
      persistSelected();
      updateGlobalIndicators();
      renderCustomSelector();
    });
    return btn;
  }

  function createSelectableVocabChip(item) {
    const btn = document.createElement('button');
    btn.type = 'button';
    const isSel = state.selectedIds.has(item.id);
    const isMas = state.masteredIds.has(item.id);
    btn.className = `selectable-chip ${isSel ? 'is-selected' : isMas ? 'is-mastered' : ''}`;
    btn.style.padding = '8px 12px';
    btn.innerHTML = `
      <span class="chip-char" style="font-size:16px;">${escapeHtml(item.kana)}</span>
      <span class="chip-romaji">${escapeHtml(item.meaning)}</span>
    `;
    btn.addEventListener('click', () => {
      if (state.selectedIds.has(item.id)) state.selectedIds.delete(item.id);
      else state.selectedIds.add(item.id);
      persistSelected();
      updateGlobalIndicators();
      renderCustomSelector();
    });
    return btn;
  }

  // ================= TAB 2: SỔ TAY & FLASHCARD SRS (Nodes 3:30 - 3:33) =================
  function computeLocalSm2(prevEntry, grade) {
    let reps = prevEntry ? prevEntry.repetitions || 0 : 0;
    let ivl = prevEntry ? prevEntry.intervalDays || 0 : 0;
    let ease = Math.max(1.3, prevEntry ? prevEntry.easeFactor || 2.5 : 2.5);
    const nowMs = Date.now();
    let nextMs = nowMs;

    if (grade <= 0) {
      reps = 0;
      ivl = 0;
      ease = Math.max(1.3, ease - 0.2);
      nextMs = nowMs + 10 * 60 * 1000;
    } else if (grade === 1) {
      reps = Math.max(1, reps);
      ivl = ivl < 1 ? 1 : Math.round(ivl * 1.2 * 10) / 10;
      ease = Math.max(1.3, ease - 0.15);
      nextMs = nowMs + ivl * 86400000;
    } else if (grade === 2) {
      reps += 1;
      ivl = reps === 1 ? 1 : reps === 2 ? 3 : Math.round(Math.max(3, ivl * ease) * 10) / 10;
      nextMs = nowMs + ivl * 86400000;
    } else {
      reps += 1;
      ivl = reps === 1 ? 4 : Math.round(Math.max(4, (ivl || 2) * ease * 1.3) * 10) / 10;
      ease = Math.min(3.2, ease + 0.15);
      nextMs = nowMs + ivl * 86400000;
    }

    return {
      repetitions: reps,
      intervalDays: ivl,
      easeFactor: Math.round(ease * 100) / 100,
      nextReviewAt: new Date(nextMs).toISOString(),
      lastGrade: grade
    };
  }

  function rebuildFlashcardDeck(customItems = null) {
    let pool = [];
    if (customItems) pool = customItems;
    else if (state.fcDeckSource === 'due') pool = getDueSrsItems();
    else if (state.fcDeckSource === 'notebook') pool = getNotebookItems();
    else pool = getSelectedItems();

    if (state.fcOnlyUnmastered) {
      pool = pool.filter((item) => !state.masteredIds.has(item.id));
    }
    if (state.fcShuffled) {
      pool = shuffleArray(pool);
    }
    state.fcDeck = [...pool];
    state.fcIndex = 0;
    state.fcFlipped = false;
  }

  function renderFlashcardSection() {
    const isDeck = state.srsSubView === 'deck';
    document.getElementById('srsDeckView').classList.toggle('hidden', !isDeck);
    document.getElementById('srsNotebookView').classList.toggle('hidden', isDeck);

    document.getElementById('srsEyebrow').textContent = isDeck ? '02 / ÔN TẬP NGẮT QUÃNG' : '02 / SỔ TAY CÁ NHÂN';
    document.getElementById('srsMainTitle').textContent = isDeck ? 'Sổ tay & Flashcard SRS' : 'Từ vựng đã lưu';
    document.getElementById('srsMainDesc').textContent = isDeck
      ? 'Mỗi lần nhớ lại là một lần ghi nhớ lâu hơn.'
      : 'Ghi lại cách liên tưởng của riêng bạn và đưa từ khó vào lịch ôn.';

    document.getElementById('fcSrsCycleBadge').classList.toggle('hidden', !isDeck);
    const dueBtn = document.getElementById('studyNotebookDueBtn');
    dueBtn.classList.toggle('hidden', isDeck);
    const dueCnt = getDueSrsItems().length;
    dueBtn.textContent = dueCnt > 0 ? `Ôn ${dueCnt} thẻ đến hạn` : `Ôn ${state.notebook.length} từ sổ tay`;

    if (isDeck) renderFlashcard();
    else renderNotebookList();
  }

  function getCurrentFlashcard() {
    if (state.fcDeck.length === 0) return null;
    if (state.fcIndex >= state.fcDeck.length) state.fcIndex = 0;
    if (state.fcIndex < 0) state.fcIndex = state.fcDeck.length - 1;
    return state.fcDeck[state.fcIndex];
  }

  function updatePillToggle(elId, active) {
    const el = document.getElementById(elId);
    el.textContent = active ? 'Đã bật' : 'Đã tắt';
    el.className = `tag-pill ${active ? 'tag-secondary' : 'tag-subtle'}`;
  }

  function renderFlashcard() {
    updatePillToggle('fcAutoAudioPill', state.fcAutoAudio);
    updatePillToggle('fcShufflePill', state.fcShuffled);
    updatePillToggle('fcOnlyUnmasteredPill', state.fcOnlyUnmastered);

    const emptyEl = document.getElementById('fcEmptyState');
    const stageEl = document.getElementById('fcStage');
    const cycleBadge = document.getElementById('fcSrsCycleBadge');

    const card = getCurrentFlashcard();
    if (!card) {
      emptyEl.classList.remove('hidden');
      stageEl.classList.add('hidden');
      cycleBadge.textContent = 'CHƯA CÓ THẺ';
      document.getElementById('fcSidebarProgressLabel').textContent = '00 / 00 THẺ';
      document.getElementById('fcProgressBar').style.width = '0%';
      document.getElementById('fcSidebarCaption').textContent = 'Chọn một nguồn để bắt đầu.';
      return;
    }

    emptyEl.classList.add('hidden');
    stageEl.classList.remove('hidden');

    const total = state.fcDeck.length;
    const idx = state.fcIndex;
    document.getElementById('fcSidebarProgressLabel').textContent = `${pad2(idx + 1)} / ${pad2(total)} THẺ`;
    document.getElementById('fcProgressBar').style.width = `${Math.round(((idx + 1) / total) * 100)}%`;
    document.getElementById('fcSidebarCaption').textContent =
      `Bạn đã hoàn thành ${state.fcCompletedInSession} thẻ trong phiên này.`;

    const srsEntry = state.srsMap[card.id];
    cycleBadge.textContent = srsEntry ? `CHU KỲ SRS ${pad2(srsEntry.repetitions || 1)}` : 'THẺ MỚI SRS';

    const cardNumText = `THẺ ${pad2(idx + 1)} / ${pad2(total)}`;
    document.getElementById('fcHeaderSideLabel').textContent = cardNumText;
    const backIdxEl = document.getElementById('fcBackIndexLabel');
    if (backIdxEl) backIdxEl.textContent = cardNumText;

    const masteryBadge = document.getElementById('fcMasteryBadge');
    masteryBadge.textContent = 'Mặt trước';
    masteryBadge.className = 'tag-pill tag-secondary';

    const inNotebook = state.notebook.some((n) => n.itemId === card.id);
    document.getElementById('fcSaveNotebookBtn').textContent = inNotebook ? 'Đã lưu sổ tay' : 'Lưu sổ tay';
    document.getElementById('fcBackSaveNbBtn').textContent = inNotebook ? 'Đã lưu sổ tay' : 'Lưu sổ tay';

    // 3D flip animation state
    const innerEl = document.getElementById('fcCardInner');
    if (innerEl) innerEl.classList.toggle('is-flipped', state.fcFlipped);

    const respBar = document.getElementById('fcResponseBar');
    if (respBar) respBar.classList.toggle('is-ready', state.fcFlipped);

    const hintEl = document.getElementById('fcGradeHintText');
    if (hintEl) {
      hintEl.textContent = state.fcFlipped
        ? 'Tốt: ôn lại sau 3 ngày. Chọn mức độ ghi nhớ của bạn (phím 1–4).'
        : 'Lật thẻ trước khi chọn mức độ ghi nhớ (bấm vào thẻ hoặc nhấn Space).';
    }

    const frontTip = document.getElementById('fcFrontTipCard');
    if (frontTip) frontTip.classList.toggle('hidden', state.fcFlipped);
    document.getElementById('fcBackGrammarBox').classList.toggle('hidden', !state.fcFlipped);

    const catTag =
      card.type === 'kana'
        ? `${card.script === 'hiragana' ? 'Hiragana' : 'Katakana'} / ${card.groupLabel}`
        : `Kana / ${card.topic}`;
    document.getElementById('fcFrontCategoryTag').textContent = catTag;

    const frontMain = document.getElementById('fcFrontMain');
    frontMain.className = 'srs-front-char';
    if (state.fcFrontMode === 'jp') {
      frontMain.textContent = card.type === 'kana' ? card.char : card.kana;
      document.getElementById('fcFrontSubHint').textContent = catTag;
    } else {
      frontMain.classList.add('is-meaning-front');
      frontMain.textContent = card.type === 'kana' ? card.romaji : card.meaning;
      document.getElementById('fcFrontSubHint').textContent = 'Hình dung chữ Nhật trước khi lật';
    }

    const tipHeading = document.getElementById('fcBackTipHeading');
    if (tipHeading) {
      tipHeading.textContent =
        card.type === 'kana'
          ? `Ghi nhớ chữ ${card.char} (${card.romaji})`
          : `Cách dùng từ ${card.kanji || card.kana}`;
    }

    // Mặt sau
    document.getElementById('fcBackJp').textContent = card.type === 'kana' ? card.char : card.kana;
    document.getElementById('fcBackRomaji').textContent = card.romaji;
    document.getElementById('fcBackMeaning').textContent =
      card.type === 'kana' ? `Âm ${card.script === 'hiragana' ? 'Hiragana' : 'Katakana'}` : card.meaning;

    const cpLabel = document.getElementById('fcCounterpartLabel');
    const cpMain = document.getElementById('fcCounterpartMain');
    const cpSub = document.getElementById('fcCounterpartSub');
    const exTokens = document.getElementById('fcExampleTokens');
    const exVi = document.getElementById('fcExampleVi');
    exTokens.innerHTML = '';

    if (card.type === 'kana') {
      cpLabel.textContent = card.script === 'hiragana' ? 'CHỮ KATAKANA TƯƠNG ỨNG' : 'CHỮ HIRAGANA TƯƠNG ỨNG';
      cpMain.textContent = card.pairChar;
      cpSub.textContent = card.groupLabel;

      const span = document.createElement('span');
      span.className = 'lookup-token';
      span.style.fontSize = '18px';
      span.textContent = card.exampleJp;
      span.addEventListener('click', (e) => {
        e.stopPropagation();
        openQuickLookup({ jp: card.exampleJp, romaji: card.exampleRomaji, vi: card.exampleVi });
      });
      exTokens.appendChild(span);
      exVi.textContent = `${card.exampleRomaji} · ${card.exampleVi}`;

      document.getElementById('fcBackGrammarText').textContent =
        card.note ||
        `Chữ ${card.char} đọc là "${card.romaji}", đối ứng với chữ ${card.pairChar}. Gặp trong từ ${card.exampleJp} (${card.exampleVi}).`;
    } else {
      cpLabel.textContent = 'KANJI / NGƯỜI ĐÓNG GÓP';
      cpMain.textContent = card.kanji || card.kana;
      cpSub.textContent = `Đóng góp: ${card.authorName || 'Hệ thống'}`;

      const rawEx = card.example || card.kana;
      const jpPart = rawEx.split('(')[0].trim();
      const viPart = rawEx.includes('(') ? rawEx.slice(rawEx.indexOf('(') + 1).replace(/\)$/, '') : card.meaning;

      jpPart.split(/\s+/).filter(Boolean).forEach((wordChunk) => {
        const span = document.createElement('span');
        span.className = 'lookup-token';
        span.style.fontSize = '18px';
        span.textContent = wordChunk;
        span.addEventListener('click', (e) => {
          e.stopPropagation();
          openQuickLookup({ jp: wordChunk, romaji: '', vi: '' });
        });
        exTokens.appendChild(span);
      });
      exVi.textContent = viPart;

      document.getElementById('fcBackGrammarText').textContent = buildExplanationForItem(card);
    }
  }

  function toggleFlipFlashcard() {
    if (!getCurrentFlashcard()) return;
    state.fcFlipped = !state.fcFlipped;
    renderFlashcard();
    if (state.fcAutoAudio && state.fcFlipped) {
      const c = getCurrentFlashcard();
      if (c) speakJapanese(c.type === 'kana' ? c.char : c.kana);
    }
  }

  async function gradeCurrentSrsCard(grade) {
    const card = getCurrentFlashcard();
    if (!card) return;

    state.fcCompletedInSession += 1;
    const nextSrs = computeLocalSm2(state.srsMap[card.id], grade);
    state.srsMap[card.id] = { itemId: card.id, ...nextSrs };

    if (grade >= 2) state.masteredIds.add(card.id);
    else if (grade === 0) state.masteredIds.delete(card.id);

    if (!state.user) {
      localStorage.setItem(LOCAL_KEYS.GUEST_SRS, JSON.stringify(state.srsMap));
      localStorage.setItem(LOCAL_KEYS.GUEST_MASTERED, JSON.stringify([...state.masteredIds]));
    } else if (!navigator.onLine) {
      pushOfflineAction({ kind: 'srs', itemId: card.id, grade });
    } else {
      apiFetch('/api/srs/review', {
        method: 'POST',
        body: JSON.stringify({ itemId: card.id, grade })
      })
        .then((res) => {
          if (res.srsCard) state.srsMap[card.id] = res.srsCard;
          applyUserBundle(res);
          handleNewBadgesNotification(res.newBadges);
          updateGlobalIndicators();
        })
        .catch(() => pushOfflineAction({ kind: 'srs', itemId: card.id, grade }));
    }

    updateGlobalIndicators();

    if (state.fcDeckSource === 'due' && grade >= 1) {
      state.fcDeck.splice(state.fcIndex, 1);
      if (state.fcIndex >= state.fcDeck.length) state.fcIndex = 0;
      state.fcFlipped = false;
      renderFlashcard();
      return;
    }

    if (state.fcDeck.length > 1) {
      state.fcFlipped = false;
      state.fcIndex = (state.fcIndex + 1) % state.fcDeck.length;
    }
    renderFlashcard();
  }

  async function saveItemToNotebook(itemId, customNote = null) {
    const map = getItemMap();
    const targetItem = map.get(itemId);
    const label = targetItem ? (targetItem.type === 'kana' ? targetItem.char : targetItem.kanji || targetItem.kana) : itemId;

    const existing = state.notebook.find((n) => n.itemId === itemId);
    const noteVal = customNote !== null ? customNote : existing ? existing.note : '';

    if (!existing) {
      state.notebook.unshift({ itemId, note: noteVal, createdAt: new Date().toISOString() });
    } else {
      existing.note = noteVal;
    }

    if (!state.user) {
      localStorage.setItem(LOCAL_KEYS.GUEST_NOTEBOOK, JSON.stringify(state.notebook));
    } else if (!navigator.onLine) {
      pushOfflineAction({ kind: 'notebook', itemId, note: noteVal });
    } else {
      try {
        const res = await apiFetch('/api/notebook', {
          method: 'POST',
          body: JSON.stringify({ itemId, note: noteVal })
        });
        if (res.notebook) state.notebook = res.notebook;
      } catch (e) {
        pushOfflineAction({ kind: 'notebook', itemId, note: noteVal });
      }
    }

    updateGlobalIndicators();
    if (state.activeTab === 'flashcard') renderFlashcardSection();

    if (customNote === null) {
      showToast(`Từ "${label}" đã được thêm vào sổ tay của bạn.`, {
        eyebrow: 'ĐÃ LƯU VÀO SỔ TAY',
        actionLabel: 'Xem sổ tay',
        onAction: () => {
          state.srsSubView = 'notebook';
          document.querySelectorAll('#srsSubTabToggle .seg-btn').forEach((b) =>
            b.classList.toggle('active', b.dataset.srsView === 'notebook')
          );
          switchTab('flashcard', { preserveDeck: true });
        }
      });
    }
  }

  async function removeNotebookItem(itemId) {
    state.notebook = state.notebook.filter((n) => n.itemId !== itemId);
    if (!state.user) {
      localStorage.setItem(LOCAL_KEYS.GUEST_NOTEBOOK, JSON.stringify(state.notebook));
    } else if (navigator.onLine) {
      apiFetch(`/api/notebook/${encodeURIComponent(itemId)}`, { method: 'DELETE' }).catch(() => {});
    }
    updateGlobalIndicators();
    renderNotebookList();
    showToast('Đã xoá mục khỏi sổ tay cá nhân.', { eyebrow: 'ĐÃ CẬP NHẬT SỔ TAY' });
  }

  function renderNotebookList() {
    const container = document.getElementById('notebookListContainer');
    const q = document.getElementById('nbSearchInput').value.trim().toLowerCase();
    const normQ = stripVietnameseTones(q);
    const statusFilter = document.getElementById('nbStatusFilter').value;
    const sortVal = document.getElementById('nbSortSelect').value;

    let items = getNotebookItems().filter((it) => {
      const isMas = state.masteredIds.has(it.id);
      if (statusFilter === 'mastered' && !isMas) return false;
      if (statusFilter === 'unmastered' && isMas) return false;
      if (!q) return true;
      const jp = it.type === 'kana' ? it.char : `${it.kana} ${it.kanji}`;
      const mean = it.type === 'kana' ? it.exampleVi : it.meaning;
      return (
        jp.toLowerCase().includes(q) ||
        it.romaji.toLowerCase().includes(q) ||
        stripVietnameseTones(mean).includes(normQ)
      );
    });

    if (sortVal === 'az') {
      items = [...items].sort((a, b) => a.romaji.localeCompare(b.romaji));
    }

    container.innerHTML = '';
    if (items.length === 0) {
      container.innerHTML = `
        <div class="surface-card" style="grid-column: 1 / -1; text-align:center;">
          <p class="eyebrow-label">SỔ TAY TRỐNG</p>
          <h3 class="screen-title" style="margin:6px 0;">Chưa có từ vựng nào khớp bộ lọc</h3>
          <p class="screen-desc">Bấm "Lưu sổ tay" trên thẻ Flashcard hoặc trong khung Tra từ nhanh để lưu từ mới.</p>
        </div>
      `;
      return;
    }

    items.forEach((item) => {
      const displayJp = item.type === 'kana' ? item.char : item.kanji || item.kana;
      const speakTxt = item.type === 'kana' ? item.char : item.kana;
      const meaning = item.type === 'kana' ? `${item.exampleJp} · ${item.exampleVi}` : item.meaning;
      const contrib = item.type === 'kana' ? item.groupLabel : `Đóng góp: ${item.authorName || 'Hệ thống'}`;

      const card = document.createElement('div');
      card.className = 'vocab-card';
      card.innerHTML = `
        <div class="vocab-card-head">
          <span class="vocab-card-jp">${escapeHtml(displayJp)}</span>
          <span class="tag-pill tag-secondary">${item.type === 'kana' ? 'KANA' : 'N5'}</span>
        </div>
        <span class="vocab-card-romaji">${escapeHtml(item.romaji)}</span>
        <span class="vocab-card-meaning">${escapeHtml(meaning)}</span>
        <hr class="hairline" />
        <span class="vocab-card-contrib">${escapeHtml(contrib)}</span>
        <div class="vocab-card-btns">
          <button type="button" class="btn btn-outline btn-xs nb-play">Nghe</button>
          <button type="button" class="btn btn-outline btn-xs nb-slow">0.75x</button>
          <button type="button" class="btn btn-danger-outline btn-xs nb-del">Xoá</button>
        </div>
        <div class="field-group" style="margin-top:4px;">
          <span class="field-label">GHI NHỚ CÁ NHÂN</span>
          <input type="text" class="field-input nb-note-input" style="font-size:13px; padding:7px 10px;" placeholder="Thêm cách liên tưởng của riêng bạn..." value="${escapeHtml(item.personalNote || '')}" />
        </div>
      `;

      card.querySelector('.nb-play').addEventListener('click', () => speakJapanese(speakTxt, 1.0));
      card.querySelector('.nb-slow').addEventListener('click', () => speakJapanese(speakTxt, 0.75));
      card.querySelector('.nb-del').addEventListener('click', () => removeNotebookItem(item.id));
      const noteInput = card.querySelector('.nb-note-input');
      noteInput.addEventListener('change', () => {
        saveItemToNotebook(item.id, noteInput.value.trim());
        showToast('Đã cập nhật ghi nhớ cá nhân.', { eyebrow: 'ĐÃ LƯU GHI CHÚ' });
      });
      container.appendChild(card);
    });
  }

  // ================= TAB 3: BÀI TẬP TƯƠNG TÁC (Nodes 3:34 - 3:38) =================
  function buildExplanationForItem(item) {
    if (item.explanation) return item.explanation;
    if (item.type === 'kana') {
      return (
        item.note ||
        state.kanaNotes[item.char] ||
        `Chữ ${item.char} (${item.romaji}) thuộc ${item.groupLabel}. Ví dụ tiêu biểu: ${item.exampleJp} (${item.exampleRomaji} — ${item.exampleVi}).`
      );
    }
    return `${item.kanji ? `${item.kanji} (${item.kana})` : item.kana} đọc là "${item.romaji}", nghĩa là "${item.meaning}".${
      item.example ? ` Ví dụ ngữ cảnh: ${item.example}.` : ''
    }`;
  }

  function renderPublicQuizFeed() {
    const listEl = document.getElementById('publicQuizFeedList');
    if (!listEl) return;
    const recent = (state.community && state.community.recentQuizzes) || [];
    listEl.innerHTML = '';

    const modeNames = {
      'mc-jp-to-vi': 'Trắc nghiệm N5',
      'mc-vi-to-jp': 'Kana & Từ',
      listening: 'Nghe hiểu',
      typing: 'Nhập đáp án',
      'grammar-fill': 'Ngữ pháp',
      matching: 'Ghép cặp',
      'mc-kana-pair': 'Đổi Kana',
      mixed: 'Tổng hợp'
    };

    if (recent.length === 0) {
      listEl.innerHTML = '<div class="activity-table-row"><span>Hệ thống</span><span>Sẵn sàng ghi nhận</span><span>Trực tiếp</span></div>';
      return;
    }

    recent.forEach((entry, idx) => {
      const row = document.createElement('div');
      row.className = 'activity-table-row';
      const mLabel = modeNames[entry.quizMode] || 'Bài tập';
      const timeLabel = idx === 0 ? 'Vừa xong' : `${idx * 2 + 1} phút trước`;
      row.innerHTML = `
        <strong style="font-weight:600;">${escapeHtml(entry.authorName)}</strong>
        <span>${escapeHtml(mLabel)} · ${entry.score}/${entry.total}</span>
        <span style="color:var(--muted);">${timeLabel}</span>
      `;
      listEl.appendChild(row);
    });
  }

  function showQuizSetup() {
    stopQuizTimer();
    state.quizActive = false;
    state.matchingActive = false;

    document.getElementById('exerciseMainTitle').textContent = 'Thiết lập bài tập';
    document.getElementById('exerciseMainDesc').textContent =
      'Chọn cách luyện phù hợp với thời gian và bộ từ bạn đang học.';

    document.getElementById('quizSetupView').classList.remove('hidden');
    document.getElementById('quizPlayView').classList.add('hidden');
    document.getElementById('matchingPlayView').classList.add('hidden');
    document.getElementById('quizResultView').classList.add('hidden');

    const selected = getSelectedItems();
    document.getElementById('quizPoolSummaryInput').textContent = `${selected.length} mục đã chọn`;
    renderPublicQuizFeed();
  }

  // --- MATCHING PAIRS (Node 3:37) ---
  function startMatchingExercise() {
    let pool = getSelectedItems();
    if (pool.length < 3) {
      pool = state.publicVocab.slice(0, 6);
    }

    const shuffled = shuffleArray(pool);
    state.matchingRounds = [];
    for (let i = 0; i < Math.min(shuffled.length, 12); i += 6) {
      const slice = shuffled.slice(i, i + 6);
      if (slice.length >= 2) state.matchingRounds.push(slice);
    }

    state.matchingRoundIdx = 0;
    state.matchingMistakesCount = 0;
    state.matchingTotalPairs = state.matchingRounds.reduce((acc, r) => acc + r.length, 0);
    state.matchingActive = true;
    state.quizStartTimeMs = Date.now();

    document.getElementById('exerciseMainTitle').textContent = 'Ghép cặp từ vựng';
    document.getElementById('exerciseMainDesc').textContent =
      'Chọn một từ ở cột trái rồi chọn nghĩa tương ứng ở cột phải.';

    document.getElementById('quizSetupView').classList.add('hidden');
    document.getElementById('quizPlayView').classList.add('hidden');
    document.getElementById('quizResultView').classList.add('hidden');
    document.getElementById('matchingPlayView').classList.remove('hidden');

    renderMatchingRound();
  }

  function renderMatchingRound() {
    const roundItems = state.matchingRounds[state.matchingRoundIdx];
    if (!roundItems) {
      finishMatchingExercise();
      return;
    }

    state.matchingSelectedLeft = null;
    state.matchingSelectedRight = null;
    state.matchingMatchedIds = new Set();

    document.getElementById('matchingPairsLeftText').textContent = `0 / ${roundItems.length} CẶP ĐÚNG`;
    document.getElementById('matchingMistakesText').textContent = `LƯỢT NHẦM: ${state.matchingMistakesCount}`;
    document.getElementById('matchingRoundText').textContent =
      `VÒNG ${pad2(state.matchingRoundIdx + 1)} / ${pad2(state.matchingRounds.length)}`;

    const leftCol = document.getElementById('matchingLeftCol');
    const rightCol = document.getElementById('matchingRightCol');
    leftCol.innerHTML = '';
    rightCol.innerHTML = '';

    const leftShuffled = shuffleArray(roundItems);
    const rightShuffled = shuffleArray(roundItems);

    leftShuffled.forEach((item, idx) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'quiz-choice-card';
      const jp = item.type === 'kana' ? item.char : item.kanji || item.kana;
      btn.innerHTML = `
        <div class="choice-card-top">
          <span class="choice-main-label jp-font">${escapeHtml(jp)}</span>
          <span class="choice-state-tag"></span>
        </div>
        <span class="choice-sub-label">${pad2(idx + 1)} / ${escapeHtml(item.romaji)}</span>
      `;
      btn.addEventListener('click', () => handleMatchCardClick('left', item, btn));
      leftCol.appendChild(btn);
    });

    rightShuffled.forEach((item) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'quiz-choice-card';
      const mean = item.type === 'kana' ? `${item.romaji} (${item.groupLabel})` : item.meaning;
      btn.innerHTML = `
        <div class="choice-card-top">
          <span class="choice-main-label">${escapeHtml(mean)}</span>
          <span class="choice-state-tag"></span>
        </div>
        <span class="choice-sub-label match-sub-status">Chưa ghép</span>
      `;
      btn.addEventListener('click', () => handleMatchCardClick('right', item, btn));
      rightCol.appendChild(btn);
    });
  }

  function handleMatchCardClick(side, item, btnEl) {
    if (state.matchingMatchedIds.has(item.id)) return;

    if (side === 'left') {
      speakJapanese(item.type === 'kana' ? item.char : item.kana);
      document.querySelectorAll('#matchingLeftCol .quiz-choice-card').forEach((b) => {
        if (!b.classList.contains('is-correct')) {
          b.classList.remove('is-selected');
          b.querySelector('.choice-state-tag').textContent = '';
        }
      });
      btnEl.classList.add('is-selected');
      btnEl.querySelector('.choice-state-tag').textContent = 'ĐANG CHỌN';
      state.matchingSelectedLeft = { item, el: btnEl };
    } else {
      document.querySelectorAll('#matchingRightCol .quiz-choice-card').forEach((b) => {
        if (!b.classList.contains('is-correct')) {
          b.classList.remove('is-selected');
          b.querySelector('.choice-state-tag').textContent = '';
        }
      });
      btnEl.classList.add('is-selected');
      btnEl.querySelector('.choice-state-tag').textContent = 'ĐANG CHỌN';
      state.matchingSelectedRight = { item, el: btnEl };
    }

    if (state.matchingSelectedLeft && state.matchingSelectedRight) {
      const left = state.matchingSelectedLeft;
      const right = state.matchingSelectedRight;
      state.matchingSelectedLeft = null;
      state.matchingSelectedRight = null;

      if (left.item.id === right.item.id) {
        state.matchingMatchedIds.add(left.item.id);
        [left.el, right.el].forEach((el) => {
          el.classList.remove('is-selected');
          el.classList.add('is-correct');
          el.disabled = true;
          el.querySelector('.choice-state-tag').textContent = 'ĐÚNG';
        });
        const rightSub = right.el.querySelector('.match-sub-status');
        if (rightSub) rightSub.textContent = 'Cặp đã ghép';

        const roundItems = state.matchingRounds[state.matchingRoundIdx];
        document.getElementById('matchingPairsLeftText').textContent =
          `${state.matchingMatchedIds.size} / ${roundItems.length} CẶP ĐÚNG`;

        if (state.matchingMatchedIds.size === roundItems.length) {
          setTimeout(() => {
            state.matchingRoundIdx += 1;
            renderMatchingRound();
          }, 420);
        }
      } else {
        state.matchingMistakesCount += 1;
        document.getElementById('matchingMistakesText').textContent = `LƯỢT NHẦM: ${state.matchingMistakesCount}`;
        [left.el, right.el].forEach((el) => {
          el.classList.remove('is-selected');
          el.classList.add('is-wrong');
          el.querySelector('.choice-state-tag').textContent = 'SAI';
        });
        const rightSub = right.el.querySelector('.match-sub-status');
        if (rightSub) rightSub.textContent = 'Chọn lại';
        setTimeout(() => {
          [left.el, right.el].forEach((el) => {
            el.classList.remove('is-wrong');
            el.querySelector('.choice-state-tag').textContent = '';
          });
          if (rightSub) rightSub.textContent = 'Chưa ghép';
        }, 520);
      }
    }
  }

  function finishMatchingExercise() {
    state.matchingActive = false;
    document.getElementById('matchingPlayView').classList.add('hidden');
    const total = state.matchingTotalPairs;
    const score = Math.max(1, total - state.matchingMistakesCount);
    state.quizQuestions = new Array(total);
    state.quizScore = score;
    state.quizBestStreak = score;
    state.quizMistakes = [];
    finishQuiz('matching');
  }

  // --- MULTIPLE CHOICE, TYPING & LISTENING QUESTIONS (Nodes 3:35 & 3:36) ---
  function buildGrammarFillQuestion(gf) {
    return {
      item: { id: gf.id, type: 'grammar', kana: gf.answer, romaji: gf.answer, meaning: gf.translation, explanation: gf.explanation },
      type: Math.random() < 0.5 ? 'mc' : 'typing',
      tag: `NGỮ PHÁP / ${gf.level.toUpperCase()}`,
      instruction: `Nghĩa câu: "${gf.translation}" — Điền trợ từ thích hợp vào chỗ trống:`,
      promptMain: gf.sentence,
      promptClass: 'is-sentence',
      choiceIsJp: true,
      audioText: gf.audioText,
      autoPlayAudio: false,
      typingTitle: 'Gõ trợ từ thích hợp',
      placeholder: 'Nhập trợ từ (vd: は, を, へ, で hoặc wa, wo, e, de)...',
      acceptedAnswers: gf.accepted.map((a) => a.toLowerCase()),
      choices: shuffleArray(gf.choices.map((c) => ({ label: c, isCorrect: c === gf.answer }))),
      exampleHeader: gf.sentence.replace('[ ___ ]', gf.answer),
      explanation: gf.explanation
    };
  }

  function buildQuestionForItem(item, requestedMode, poolItems) {
    let mode = requestedMode;
    if (mode === 'mixed') {
      const modes = ['mc-jp-to-vi', 'mc-vi-to-jp', 'listening', 'typing'];
      if (item.type === 'kana') modes.push('mc-kana-pair');
      mode = modes[Math.floor(Math.random() * modes.length)];
    }
    if (mode === 'mc-kana-pair' && item.type !== 'kana') mode = 'mc-jp-to-vi';

    const tag =
      item.type === 'kana'
        ? `${item.script.toUpperCase()} / ${item.groupLabel.toUpperCase()}`
        : `N5 / ${item.topic.toUpperCase()}`;
    const audioText = item.type === 'kana' ? item.char : item.kana;
    const explanation = buildExplanationForItem(item);
    const exampleHeader =
      item.type === 'kana'
        ? `${item.exampleJp} (${item.exampleRomaji} · ${item.exampleVi})`
        : item.example || `${item.kana} (${item.romaji})`;

    if (mode === 'typing') {
      if (item.type === 'kana') {
        return {
          item,
          type: 'typing',
          tag,
          instruction: 'Chữ cái này có cách đọc Romaji là gì?',
          promptMain: item.char,
          promptClass: '',
          audioText,
          autoPlayAudio: false,
          typingTitle: 'Gõ cách đọc Romaji',
          placeholder: 'VD: ka, shi, tsu...',
          acceptedAnswers: item.acceptedRomaji.map((r) => r.toLowerCase()),
          exampleHeader,
          explanation
        };
      }
      const rawMeanings = item.meaning.split(/[\/,]/).map((s) => s.trim().toLowerCase()).filter(Boolean);
      const accepted = new Set([
        item.romaji.toLowerCase().trim(),
        item.kana.toLowerCase().trim(),
        item.meaning.toLowerCase().trim(),
        stripVietnameseTones(item.meaning),
        ...rawMeanings,
        ...rawMeanings.map(stripVietnameseTones)
      ]);
      return {
        item,
        type: 'typing',
        tag,
        instruction: 'Từ này có nghĩa tiếng Việt (hoặc Romaji) là gì?',
        promptMain: item.kana,
        promptClass: '',
        audioText,
        autoPlayAudio: false,
        typingTitle: 'Gõ nghĩa tiếng Việt',
        placeholder: 'Nhập nghĩa tiếng Việt hoặc Romaji...',
        acceptedAnswers: [...accepted],
        exampleHeader,
        explanation
      };
    }

    let instruction = '';
    let promptMain = '';
    let promptClass = '';
    let choiceIsJp = false;
    let autoPlayAudio = false;
    let getLabel = null;

    if (mode === 'listening') {
      autoPlayAudio = true;
      promptClass = 'is-vi-text';
      promptMain = 'Nghe âm thanh';
      instruction = 'Bấm Nghe 1.0x hoặc 0.75x rồi chọn đáp án khớp với từ vừa phát.';
      if (item.type === 'kana') {
        choiceIsJp = true;
        getLabel = (it) => (it.type === 'kana' ? `${it.char} (${it.romaji})` : it.kana);
      } else {
        choiceIsJp = false;
        getLabel = (it) => (it.type === 'vocab' ? `${it.meaning} (${it.kana})` : it.romaji);
      }
    } else if (mode === 'mc-jp-to-vi') {
      choiceIsJp = false;
      instruction = item.type === 'kana' ? 'Chữ cái này đọc là gì?' : 'Từ này có nghĩa là gì?';
      promptMain = item.type === 'kana' ? item.char : item.kana;
      getLabel = (it) => (it.type === 'kana' ? it.romaji : it.meaning);
    } else if (mode === 'mc-vi-to-jp') {
      promptClass = 'is-vi-text';
      choiceIsJp = true;
      instruction = 'Chọn chữ tiếng Nhật tương ứng:';
      promptMain = item.type === 'kana' ? item.romaji : item.meaning;
      getLabel = (it) => (it.type === 'kana' ? it.char : it.kana);
    } else {
      choiceIsJp = true;
      instruction = `Chọn chữ ${item.script === 'hiragana' ? 'Katakana' : 'Hiragana'} tương ứng:`;
      promptMain = item.char;
      getLabel = (it) => it.pairChar;
    }

    const correctLabel = getLabel(item);
    const sameTypeInPool = shuffleArray(
      poolItems.filter((cand) => cand.id !== item.id && cand.type === item.type && (item.type !== 'kana' || cand.script === item.script))
    );
    const fallbackGlobal = shuffleArray(
      item.type === 'kana'
        ? state.kanaItems.filter((cand) => cand.script === item.script && cand.id !== item.id)
        : state.publicVocab.filter((cand) => cand.id !== item.id)
    );

    const distractors = [];
    const usedLabels = new Set([correctLabel]);
    for (const cand of [...sameTypeInPool, ...fallbackGlobal]) {
      if (distractors.length >= 3) break;
      const lbl = getLabel(cand);
      if (lbl && !usedLabels.has(lbl)) {
        usedLabels.add(lbl);
        distractors.push({ label: lbl, isCorrect: false });
      }
    }

    return {
      item,
      type: 'mc',
      tag,
      instruction,
      promptMain,
      promptClass,
      choiceIsJp,
      audioText,
      autoPlayAudio,
      choices: shuffleArray([{ label: correctLabel, isCorrect: true }, ...distractors]),
      exampleHeader,
      explanation
    };
  }

  function startQuiz(customPool = null) {
    const requestedMode = document.getElementById('quizModeSelect').value;
    if (requestedMode === 'matching' && !customPool) {
      startMatchingExercise();
      return;
    }

    if (requestedMode === 'grammar-fill' && !customPool) {
      state.quizQuestions = shuffleArray(state.grammarExercises).map((gf) => buildGrammarFillQuestion(gf));
    } else {
      let pool = customPool && customPool.length > 0 ? customPool : getSelectedItems();
      if (pool.length === 0) {
        setDefaultStarterSelection();
        updateGlobalIndicators();
        pool = getSelectedItems();
      }

      const targetCount = customPool ? pool.length : state.quizCountSetting;
      let questionItems = [];
      while (questionItems.length < targetCount) {
        questionItems = questionItems.concat(shuffleArray(pool));
      }
      questionItems = questionItems.slice(0, targetCount);

      state.quizQuestions = questionItems.map((it, idx) => {
        if (requestedMode === 'mixed' && state.grammarExercises.length > 0 && idx % 5 === 4) {
          return buildGrammarFillQuestion(state.grammarExercises[idx % state.grammarExercises.length]);
        }
        return buildQuestionForItem(it, requestedMode, pool);
      });
    }

    state.quizIndex = 0;
    state.quizScore = 0;
    state.quizStreak = 0;
    state.quizBestStreak = 0;
    state.quizMistakes = [];
    state.quizTimerSec = state.quizTimerSetting;
    state.quizStartTimeMs = Date.now();
    state.quizActive = true;

    document.getElementById('quizSetupView').classList.add('hidden');
    document.getElementById('matchingPlayView').classList.add('hidden');
    document.getElementById('quizResultView').classList.add('hidden');
    document.getElementById('quizPlayView').classList.remove('hidden');

    renderCurrentQuizQuestion();
  }

  function stopQuizTimer() {
    if (state.quizTimerInterval) {
      clearInterval(state.quizTimerInterval);
      state.quizTimerInterval = null;
    }
  }

  function startQuestionTimer() {
    stopQuizTimer();
    const timerBadge = document.getElementById('quizTimerBadge');
    if (state.quizTimerSec <= 0) {
      timerBadge.textContent = 'KHÔNG GIỚI HẠN';
      return;
    }
    state.quizTimeLeft = state.quizTimerSec;
    timerBadge.textContent = `CÒN 00:${pad2(state.quizTimeLeft)}`;
    state.quizTimerInterval = setInterval(() => {
      state.quizTimeLeft -= 1;
      timerBadge.textContent = `CÒN 00:${pad2(state.quizTimeLeft)}`;
      if (state.quizTimeLeft <= 0) {
        stopQuizTimer();
        handleQuizAnswerResult(false, 'Hết thời gian');
      }
    }, 1000);
  }

  function renderCurrentQuizQuestion() {
    const q = state.quizQuestions[state.quizIndex];
    if (!q) {
      finishQuiz();
      return;
    }

    state.quizAnswered = false;
    const total = state.quizQuestions.length;

    document.getElementById('exerciseMainTitle').textContent = q.type === 'typing' ? 'Nhập đáp án' : 'Chọn đáp án';
    document.getElementById('exerciseMainDesc').textContent = 'Đọc câu hỏi, nghe lại nếu cần và chọn đáp án phù hợp.';

    document.getElementById('quizProgressText').textContent = `CÂU ${pad2(state.quizIndex + 1)} / ${pad2(total)}`;
    document.getElementById('quizScoreBadge').textContent = `ĐIỂM ${pad2(state.quizScore * 10)}`;
    document.getElementById('quizStreakBadge').textContent = `CHUỖI ${pad2(state.quizStreak)}`;

    document.getElementById('quizQuestionTag').textContent = q.tag;
    document.getElementById('quizPromptInstruction').textContent = q.instruction;

    const promptMainEl = document.getElementById('quizPromptMain');
    promptMainEl.textContent = q.promptMain;
    promptMainEl.className = `quiz-prompt-big ${q.promptClass || ''}`;

    const showAudio = Boolean(q.audioText) && (q.promptClass !== 'is-vi-text' || q.autoPlayAudio);
    document.getElementById('quizAudioControls').classList.toggle('hidden', !showAudio);
    if (q.autoPlayAudio && q.audioText) speakJapanese(q.audioText);

    const mcPanel = document.getElementById('quizMcPanel');
    const mcContainer = document.getElementById('quizMcChoices');
    const typingBox = document.getElementById('quizTypingBox');
    document.getElementById('quizFeedbackBox').classList.add('hidden');
    mcContainer.innerHTML = '';

    const letters = ['A', 'B', 'C', 'D'];
    if (q.type === 'mc') {
      mcPanel.classList.remove('hidden');
      typingBox.classList.add('hidden');
      q.choices.forEach((choice, i) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'quiz-choice-card';
        btn.innerHTML = `
          <div class="choice-card-top">
            <span class="choice-main-label ${q.choiceIsJp ? 'jp-font' : ''}">${escapeHtml(choice.label)}</span>
            <span class="choice-state-tag"></span>
          </div>
          <span class="choice-sub-label">${letters[i]} / Lựa chọn</span>
        `;
        btn.addEventListener('click', () => selectMcChoice(i));
        mcContainer.appendChild(btn);
      });
    } else {
      mcPanel.classList.add('hidden');
      typingBox.classList.remove('hidden');
      document.getElementById('quizTypingHeading').textContent = q.typingTitle || 'Gõ đáp án tương ứng';
      const input = document.getElementById('quizTypingInput');
      input.value = '';
      input.disabled = false;
      input.placeholder = q.placeholder;
      setTimeout(() => input.focus(), 30);
    }

    startQuestionTimer();
  }

  function selectMcChoice(choiceIdx) {
    if (state.quizAnswered) return;
    const q = state.quizQuestions[state.quizIndex];
    if (!q || q.type !== 'mc' || !q.choices[choiceIdx]) return;

    stopQuizTimer();
    const letters = ['A', 'B', 'C', 'D'];
    const chosen = q.choices[choiceIdx];
    document.querySelectorAll('#quizMcChoices .quiz-choice-card').forEach((btn, idx) => {
      btn.disabled = true;
      const tagEl = btn.querySelector('.choice-state-tag');
      const subEl = btn.querySelector('.choice-sub-label');
      if (q.choices[idx].isCorrect) {
        btn.classList.add('is-correct');
        tagEl.textContent = 'ĐÚNG';
        subEl.textContent = `${letters[idx]} / Đáp án đúng`;
      } else if (idx === choiceIdx && !chosen.isCorrect) {
        btn.classList.add('is-wrong');
        tagEl.textContent = 'SAI';
        subEl.textContent = `${letters[idx]} / Bạn đã chọn`;
      }
    });
    handleQuizAnswerResult(chosen.isCorrect, chosen.label);
  }

  function submitTypingAnswer(rawVal, skipped = false) {
    if (state.quizAnswered) return;
    const q = state.quizQuestions[state.quizIndex];
    if (!q || q.type !== 'typing') return;
    const val = rawVal.trim().toLowerCase();
    if (!val && !skipped) return;

    stopQuizTimer();
    document.getElementById('quizTypingInput').disabled = true;
    if (skipped) {
      handleQuizAnswerResult(false, 'bỏ qua');
      return;
    }
    const norm = stripVietnameseTones(val);
    const isCorrect = q.acceptedAnswers.some((ans) => ans === val || stripVietnameseTones(ans) === norm);
    handleQuizAnswerResult(isCorrect, rawVal.trim());
  }

  function handleQuizAnswerResult(isCorrect, chosenText = '') {
    state.quizAnswered = true;
    const q = state.quizQuestions[state.quizIndex];

    if (isCorrect) {
      state.quizScore += 1;
      state.quizStreak += 1;
      if (state.quizStreak > state.quizBestStreak) state.quizBestStreak = state.quizStreak;
    } else {
      state.quizStreak = 0;
      if (q.item && q.item.type !== 'grammar' && !state.quizMistakes.some((m) => m.item.id === q.item.id)) {
        state.quizMistakes.push({ item: q.item, userChoice: chosenText });
      }
    }

    document.getElementById('quizScoreBadge').textContent = `ĐIỂM ${pad2(state.quizScore * 10)}`;
    document.getElementById('quizStreakBadge').textContent = `CHUỖI ${pad2(state.quizStreak)}`;

    document.getElementById('quizFeedbackTitle').textContent = isCorrect
      ? 'GHI CHÚ NGỮ PHÁP · CHÍNH XÁC'
      : 'GHI CHÚ NGỮ PHÁP · CẦN LƯU Ý';
    document.getElementById('quizFeedbackDetail').textContent = q.exampleHeader || '';
    document.getElementById('quizGrammarExplanation').textContent = q.explanation || '';
    document.getElementById('quizNextQuestionBtn').textContent =
      state.quizIndex + 1 >= state.quizQuestions.length ? 'Xem kết quả' : 'Câu tiếp theo';
    document.getElementById('quizFeedbackBox').classList.remove('hidden');
  }

  function nextQuizQuestion() {
    if (!state.quizAnswered) return;
    state.quizIndex += 1;
    if (state.quizIndex >= state.quizQuestions.length) finishQuiz();
    else renderCurrentQuizQuestion();
  }

  function finishQuiz(forcedModeName = null) {
    stopQuizTimer();
    state.quizActive = false;

    const total = state.quizQuestions.length;
    const accuracy = total > 0 ? Math.round((state.quizScore / total) * 100) : 0;
    const elapsedSec = Math.max(1, Math.round((Date.now() - (state.quizStartTimeMs || Date.now())) / 1000));
    const mm = pad2(Math.floor(elapsedSec / 60));
    const ss = pad2(elapsedSec % 60);
    const xpEarned = state.quizScore * 3 + (accuracy === 100 && total >= 5 ? 10 : 0);

    document.getElementById('exerciseMainTitle').textContent = 'Kết quả phiên luyện';
    document.getElementById('exerciseMainDesc').textContent =
      `Bạn đã hoàn thành ${total} câu. Xem lại các mục dễ nhầm trước khi luyện tiếp.`;

    document.getElementById('quizPlayView').classList.add('hidden');
    document.getElementById('quizResultView').classList.remove('hidden');

    document.getElementById('resultCorrectCount').textContent = `${pad2(state.quizScore)}/${pad2(total)}`;
    document.getElementById('resultElapsedText').textContent = `${mm}:${ss}`;
    document.getElementById('resultXpEarnedText').textContent = `+${xpEarned} XP`;

    let rank = 'HẠNG S';
    let title = 'Xuất sắc tuyệt đối.';
    if (accuracy < 50) {
      rank = 'HẠNG C';
      title = 'Khởi đầu cần củng cố.';
    } else if (accuracy < 80) {
      rank = 'HẠNG B';
      title = 'Đang đi đúng hướng.';
    } else if (accuracy < 100) {
      rank = 'HẠNG A';
      title = 'Một bước tiến rõ ràng.';
    }
    document.getElementById('resultRankPill').textContent = rank;
    document.getElementById('resultTitle').textContent = title;

    const quizMode = forcedModeName || document.getElementById('quizModeSelect').value;
    if (navigator.onLine) {
      apiFetch('/api/quiz/attempt', {
        method: 'POST',
        body: JSON.stringify({ score: state.quizScore, total, quizMode })
      })
        .then((res) => {
          applyUserBundle(res);
          handleNewBadgesNotification(res.newBadges);
          updateGlobalIndicators();
          renderPublicQuizFeed();
        })
        .catch(() => {});
    }

    const mistakesSection = document.getElementById('resultMistakesSection');
    const mistakesList = document.getElementById('resultMistakesList');
    const retryWrongBtn = document.getElementById('retryWrongQuizBtn');
    const studyWrongBtn = document.getElementById('studyWrongFlashcardBtn');
    mistakesList.innerHTML = '';

    if (state.quizMistakes.length === 0) {
      mistakesSection.classList.add('hidden');
      retryWrongBtn.classList.add('hidden');
      studyWrongBtn.classList.add('hidden');
    } else {
      mistakesSection.classList.remove('hidden');
      retryWrongBtn.classList.remove('hidden');
      studyWrongBtn.classList.remove('hidden');

      state.quizMistakes.forEach(({ item, userChoice }) => {
        const row = document.createElement('div');
        row.className = 'mistake-review-row';
        const displayJp = item.type === 'kana' ? item.char : item.kanji || item.kana;
        const speakTxt = item.type === 'kana' ? item.char : item.kana;
        const mean = item.type === 'kana' ? item.exampleVi : item.meaning;
        row.innerHTML = `
          <div style="display:flex; align-items:baseline; gap:10px; flex-wrap:wrap;">
            <span style="font-family:var(--font-jp); font-size:22px; font-weight:700;">${escapeHtml(displayJp)}</span>
            <span style="font-size:13px; font-weight:700; color:var(--secondary);">${escapeHtml(item.romaji)}</span>
            <span style="font-size:13px; color:var(--muted);">${escapeHtml(mean)}${userChoice ? ` · Bạn đã chọn "${escapeHtml(userChoice)}".` : ''}</span>
          </div>
          <button type="button" class="btn btn-outline btn-xs">Nghe 0.75x</button>
        `;
        row.querySelector('button').addEventListener('click', () => speakJapanese(speakTxt, 0.75));
        mistakesList.appendChild(row);
      });
    }
  }

  // ================= TAB 4: LUYỆN 4 KỸ NĂNG (Nodes 3:39 - 3:42) =================
  async function recordSkillPracticed(skillName) {
    if (state.user && navigator.onLine) {
      try {
        const res = await apiFetch('/api/skills/complete', {
          method: 'POST',
          body: JSON.stringify({ skill: skillName })
        });
        applyUserBundle(res);
        handleNewBadgesNotification(res.newBadges);
        updateGlobalIndicators();
      } catch (e) {}
    }
  }

  function renderActiveSkillView() {
    const metaMap = {
      listening: { title: 'Luyện nghe', desc: 'Phân biệt âm gần nhau qua từ vựng và câu ngắn.', badge: 'BÀI 01 / N5' },
      speaking: { title: 'Luyện nói', desc: 'Đọc theo mẫu, kiểm tra từng âm tiết và luyện cao độ.', badge: 'BÀI 02 / N5' },
      reading: { title: 'Luyện đọc', desc: 'Đọc một đoạn ngắn và chạm vào từ để xem nghĩa.', badge: 'BÀI 03 / N5' },
      writing: { title: 'Luyện viết', desc: 'Tập viết theo ô hướng dẫn rồi gõ lại Kana từ Romaji.', badge: 'BÀI 04 / N5' }
    };
    const m = metaMap[state.activeSkillView] || metaMap.listening;
    document.getElementById('skillScreenTitle').textContent = m.title;
    document.getElementById('skillScreenDesc').textContent = m.desc;
    document.getElementById('skillBadgeTag').textContent = m.badge;

    ['listening', 'speaking', 'reading', 'writing'].forEach((sk) => {
      document.getElementById(`skill-${sk}`).classList.toggle('hidden', state.activeSkillView !== sk);
    });

    if (state.activeSkillView === 'listening') generateSkillListeningQuestion();
    else if (state.activeSkillView === 'speaking') renderSpeakingPractice();
    else if (state.activeSkillView === 'reading') renderReadingPractice();
    else if (state.activeSkillView === 'writing') renderWritingPractice();
  }

  // 4A: Listening
  function generateSkillListeningQuestion() {
    const pool = state.publicVocab.length >= 4 ? state.publicVocab : state.kanaItems;
    if (pool.length < 4) return;
    const shuffled = shuffleArray(pool);
    const target = shuffled[0];
    const options = shuffleArray(shuffled.slice(0, 4));
    state.skillListenCurrent = target;

    document.getElementById('listenItemIndexLabel').textContent = `NGHE / MỤC ${pad2(state.skillListenCounter)}`;
    const choicesBox = document.getElementById('skillListeningChoices');
    choicesBox.innerHTML = '';

    const jpText = target.type === 'vocab' ? target.kana : target.char;
    speakJapanese(jpText, 1.0);

    document.getElementById('skillListeningNoteText').textContent =
      'Bấm Phát 1.0x hoặc Phát 0.75x rồi chọn từ đúng ở khung bên phải.';

    options.forEach((opt) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'quiz-choice-card';
      const mainJp = opt.type === 'vocab' ? opt.kana : opt.char;
      const subTxt = opt.type === 'vocab' ? `${opt.romaji} · ${opt.meaning}` : opt.romaji;
      btn.innerHTML = `
        <div class="choice-card-top">
          <span class="choice-main-label jp-font">${escapeHtml(mainJp)}</span>
          <span class="choice-state-tag"></span>
        </div>
        <span class="choice-sub-label">${escapeHtml(subTxt)}</span>
      `;
      btn.addEventListener('click', () => {
        const isOk = opt.id === target.id;
        choicesBox.querySelectorAll('.quiz-choice-card').forEach((b, bIdx) => {
          b.disabled = true;
          if (options[bIdx].id === target.id) {
            b.classList.add('is-correct');
            b.querySelector('.choice-state-tag').textContent = 'ĐÚNG';
          } else if (options[bIdx].id === opt.id && !isOk) {
            b.classList.add('is-wrong');
            b.querySelector('.choice-state-tag').textContent = 'SAI';
          }
        });
        document.getElementById('skillListeningNoteText').textContent = buildExplanationForItem(target);
        state.skillListenCounter += 1;
        if (isOk) recordSkillPracticed('listening');
      });
      choicesBox.appendChild(btn);
    });
  }

  // 4B: Speaking & Mora Pitch Accent
  function splitIntoMora(jpStr) {
    const clean = jpStr.replace(/[、。！？\s]/g, '');
    const smalls = 'ゃゅょャュョぁぃぅぇぉァィゥェォ';
    const moras = [];
    for (let i = 0; i < clean.length; i++) {
      const ch = clean[i];
      if (i + 1 < clean.length && smalls.includes(clean[i + 1])) {
        moras.push(ch + clean[i + 1]);
        i++;
      } else {
        moras.push(ch);
      }
    }
    return moras.slice(0, 8);
  }

  function renderSpeakingPractice() {
    if (state.speakingItems.length === 0) return;
    const item = state.speakingItems[state.speakingIdx % state.speakingItems.length];
    document.getElementById('speakingLevelTag').textContent = `PHÁT ÂM / ${item.level.toUpperCase()}`;
    document.getElementById('speakingJpText').textContent = item.jp;
    document.getElementById('speakingSubMeta').textContent = `${item.romaji} · ${item.vi}`;
    document.getElementById('speakingTipText').textContent = item.tip;

    const pitchRow = document.getElementById('speakingPitchRow');
    pitchRow.innerHTML = '';
    const moras = splitIntoMora(item.jp);
    moras.forEach((m, idx) => {
      const isHigh = idx === 1 || (moras.length > 4 && idx === 2);
      const box = document.createElement('div');
      box.className = `mora-box ${isHigh ? 'pitch-high' : ''}`;
      box.innerHTML = `
        <span class="mora-char">${escapeHtml(m)}</span>
        <span class="mora-pitch-lbl">${isHigh ? 'CAO' : 'THẤP'}</span>
      `;
      pitchRow.appendChild(box);
    });
  }

  async function startVoiceRecording() {
    const recBtn = document.getElementById('speakingRecordBtn');
    const stopBtn = document.getElementById('speakingStopBtn');
    const playRecBtn = document.getElementById('speakingPlayRecordedBtn');
    const statusLbl = document.getElementById('speakingRecordStatusLabel');
    const transcriptEl = document.getElementById('speakingTranscriptResult');
    const item = state.speakingItems[state.speakingIdx % state.speakingItems.length];

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      showToast('Trình duyệt không hỗ trợ truy cập micro thu âm.', { eyebrow: 'THIẾT BỊ THU ÂM' });
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      state.recordedChunks = [];
      state.mediaRecorder = new MediaRecorder(stream);

      state.mediaRecorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) state.recordedChunks.push(ev.data);
      };

      state.mediaRecorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const mimeType = state.mediaRecorder.mimeType || 'audio/webm';
        const blob = new Blob(state.recordedChunks, { type: mimeType });
        document.getElementById('speakingRecordedAudio').src = URL.createObjectURL(blob);
        playRecBtn.disabled = false;
        recBtn.textContent = 'Ghi âm lại';

        const aiBox = document.getElementById('speakingAiFeedbackBox');
        const aiTitle = document.getElementById('speakingAiVerdictTitle');
        const aiText = document.getElementById('speakingAiFeedbackText');

        // Gửi bản thu lên Gemini AI chấm phát âm (nếu server có GEMINI_API_KEY)
        if (navigator.onLine && blob.size > 200) {
          statusLbl.textContent = 'BẢN GHI / AI ĐANG CHẤM...';
          transcriptEl.textContent = 'Đang phân tích giọng đọc bằng AI...';
          try {
            const fd = new FormData();
            fd.append('audio', blob, 'recording.webm');
            fd.append('targetJp', item.jp || '');
            fd.append('targetRomaji', item.romaji || '');
            fd.append('targetVi', item.vi || '');

            const resp = await fetch('/api/speaking/evaluate', {
              method: 'POST',
              credentials: 'same-origin',
              body: fd
            });
            const data = await resp.json().catch(() => ({}));

            if (resp.ok && data.aiEnabled) {
              document.getElementById('speakingMatchScoreText').textContent = `${data.score}%`;
              document.getElementById('speakingMatchBar').style.width = `${data.score}%`;
              statusLbl.textContent = `AI CHẤM · ${String(data.verdict || '').toUpperCase()}`;
              transcriptEl.textContent = data.heardRomaji
                ? `AI nghe được: "${data.heardJp}" (${data.heardRomaji})`
                : `AI nghe được: "${data.heardJp}"`;
              if (aiBox && aiTitle && aiText) {
                aiTitle.textContent = `AI NHẬN XÉT · ${data.verdict} (${data.score}%)`;
                aiText.textContent = data.feedbackVi || '';
                aiBox.classList.remove('hidden');
              }
              if (data.score >= 70) recordSkillPracticed('speaking');
              return;
            }
            if (!resp.ok && data.error) {
              statusLbl.textContent = 'BẢN GHI / LỖI AI';
              if (aiBox && aiTitle && aiText) {
                aiTitle.textContent = 'THÔNG BÁO AI';
                aiText.textContent = data.error;
                aiBox.classList.remove('hidden');
              }
              return;
            }
          } catch (e) {}
        }

        statusLbl.textContent = 'BẢN GHI / ĐÃ LƯU';
      };

      state.mediaRecorder.start();
      recBtn.disabled = true;
      stopBtn.disabled = false;
      statusLbl.textContent = 'BẢN GHI / ĐANG THU ÂM';
      transcriptEl.textContent = 'Đang thu âm giọng đọc...';

      const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (SpeechRec) {
        state.speechRecognizer = new SpeechRec();
        state.speechRecognizer.lang = 'ja-JP';
        state.speechRecognizer.interimResults = false;
        state.speechRecognizer.onresult = (event) => {
          const spoken = (event.results[0] && event.results[0][0] && event.results[0][0].transcript) || '';
          const cleanTarget = item.jp.replace(/[、。！？\s]/g, '');
          const cleanSpoken = spoken.replace(/[、。！？\s]/g, '');
          let matches = 0;
          for (const ch of cleanTarget) {
            if (cleanSpoken.includes(ch)) matches += 1;
          }
          const pct = cleanTarget.length ? Math.min(100, Math.max(40, Math.round((matches / cleanTarget.length) * 100))) : 85;
          document.getElementById('speakingMatchScoreText').textContent = `${pct}%`;
          document.getElementById('speakingMatchBar').style.width = `${pct}%`;
          transcriptEl.textContent = `Nhận diện: "${spoken}"`;
          recordSkillPracticed('speaking');
        };
        state.speechRecognizer.onerror = () => {
          document.getElementById('speakingMatchScoreText').textContent = '85%';
          document.getElementById('speakingMatchBar').style.width = '85%';
          transcriptEl.textContent = 'Đã lưu bản thu. Bấm "Nghe bản ghi" để đối chiếu.';
        };
        state.speechRecognizer.start();
      } else {
        document.getElementById('speakingMatchScoreText').textContent = '88%';
        document.getElementById('speakingMatchBar').style.width = '88%';
        transcriptEl.textContent = 'Đã thu xong. Bấm "Nghe bản ghi" để tự đối chiếu cao độ.';
      }
    } catch (err) {
      showToast('Vui lòng cho phép quyền sử dụng Micro trên trình duyệt.', { eyebrow: 'QUYỀN MICRO' });
    }
  }

  function stopVoiceRecording() {
    document.getElementById('speakingRecordBtn').disabled = false;
    document.getElementById('speakingStopBtn').disabled = true;
    if (state.speechRecognizer) {
      try {
        state.speechRecognizer.stop();
      } catch (e) {}
      state.speechRecognizer = null;
    }
    if (state.mediaRecorder && state.mediaRecorder.state !== 'inactive') {
      state.mediaRecorder.stop();
    }
  }

  // 4C: Reading & Inline Word Inspector (Node 3:41)
  function initReadingLessonSelect() {
    const sel = document.getElementById('readingLessonSelect');
    sel.innerHTML = '';
    state.lessons.forEach((les, idx) => {
      const opt = document.createElement('option');
      opt.value = String(idx);
      const isDone = state.completedLessons.has(les.id);
      opt.textContent = isDone ? `${les.title} (Đã đọc)` : les.title;
      sel.appendChild(opt);
    });
  }

  function inspectReadingToken(tok) {
    state.readingCurrentToken = tok;
    document.getElementById('readingSelectedJp').textContent = tok.jp;
    document.getElementById('readingSelectedMeta').textContent = `${tok.romaji} · ${tok.vi}`;
  }

  function renderReadingPractice() {
    const lesson = state.lessons[state.readingLessonIdx] || state.lessons[0];
    if (!lesson) return;

    initReadingLessonSelect();
    document.getElementById('readingLessonSelect').value = String(state.readingLessonIdx);
    document.getElementById('readingPassageTitle').textContent = lesson.title;

    const doneBtn = document.getElementById('markReadingDoneBtn');
    if (doneBtn) {
      const isDone = state.completedLessons.has(lesson.id);
      const hasNext = state.readingLessonIdx < state.lessons.length - 1;
      if (isDone) {
        doneBtn.className = 'btn btn-secondary btn-md';
        doneBtn.textContent = hasNext ? 'Đã đọc xong · Sang bài tiếp' : 'Đã hoàn thành bài đọc';
      } else {
        doneBtn.className = 'btn btn-primary btn-md';
        doneBtn.textContent = 'Đã đọc xong';
      }
    }

    const box = document.getElementById('readingDialogueBox');
    box.innerHTML = '';
    const translations = [];
    let firstTok = null;

    (lesson.dialogue || []).forEach((line) => {
      translations.push(line.vi);
      const sentDiv = document.createElement('div');
      sentDiv.className = 'reading-jp-sentence';
      (line.tokens || []).forEach((tok) => {
        if (!firstTok) firstTok = tok;
        const span = document.createElement('span');
        span.className = 'lookup-token';
        span.style.marginRight = '6px';
        span.textContent = tok.jp;
        span.addEventListener('click', () => {
          speakJapanese(tok.jp);
          inspectReadingToken(tok);
        });
        sentDiv.appendChild(span);
      });
      box.appendChild(sentDiv);
    });

    if (firstTok) inspectReadingToken(firstTok);
    document.getElementById('readingFullTranslation').textContent = translations.join(' ');
    document.getElementById('readingGrammarNoteBox').textContent = lesson.grammarPoint.content;
  }

  // 4D: Writing Canvas & Kana Typing (Node 3:42)
  function initWritingCanvas() {
    const canvas = document.getElementById('writingCanvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    let drawing = false;

    function getPos(e) {
      const rect = canvas.getBoundingClientRect();
      return { x: e.clientX - rect.left, y: e.clientY - rect.top };
    }

    canvas.addEventListener('pointerdown', (e) => {
      drawing = true;
      canvas.setPointerCapture(e.pointerId);
      const p = getPos(e);
      ctx.lineWidth = 7;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      ctx.strokeStyle = document.documentElement.getAttribute('data-theme') === 'dark' ? '#f2f3f7' : '#191b22';
      ctx.beginPath();
      ctx.moveTo(p.x, p.y);
    });

    canvas.addEventListener('pointermove', (e) => {
      if (!drawing) return;
      const p = getPos(e);
      ctx.lineTo(p.x, p.y);
      ctx.stroke();
    });

    const endDraw = () => {
      drawing = false;
    };
    canvas.addEventListener('pointerup', endDraw);
    canvas.addEventListener('pointercancel', endDraw);
  }

  function clearWritingCanvas() {
    const canvas = document.getElementById('writingCanvas');
    if (!canvas) return;
    canvas.getContext('2d').clearRect(0, 0, canvas.width, canvas.height);
  }

  function pickNextWritingDictation() {
    const pool = getSelectedItems().filter((i) => i.type === 'kana');
    const list = pool.length > 0 ? pool : state.kanaItems;
    if (!list.length) return;
    state.writingDictationItem = list[Math.floor(Math.random() * list.length)];
    document.getElementById('writingTypeEyebrow').textContent =
      `BÀI GÕ / ${state.writingDictationItem.script.toUpperCase()}`;
    document.getElementById('writingDictationPromptText').textContent = state.writingDictationItem.romaji;
    document.getElementById('writingDictationInput').value = '';
    document.getElementById('writingDictationFeedback').textContent =
      'Gõ chữ Kana tương ứng (hoặc gõ lại chính xác Romaji) rồi bấm Kiểm tra.';
  }

  function renderWritingPractice() {
    if (state.kanaItems.length === 0) return;
    const pool = getSelectedItems().filter((i) => i.type === 'kana');
    const kanaList = pool.length > 0 ? pool : state.kanaItems;
    const item = kanaList[state.writingCharIdx % kanaList.length];

    const guideEl = document.getElementById('writingGuideChar');
    guideEl.textContent = item.char;
    guideEl.style.visibility = state.writingGuideVisible ? 'visible' : 'hidden';
    clearWritingCanvas();

    if (!state.writingDictationItem) pickNextWritingDictation();
  }

  // ================= TAB 5: KHO TỪ VỰNG & BẢNG GOJŪON (Nodes 3:43 & 3:44) =================
  function renderReferenceTab() {
    const isVocab = state.refSubView === 'vocab';
    document.getElementById('refVocabSection').classList.toggle('hidden', !isVocab);
    document.getElementById('refChartSection').classList.toggle('hidden', isVocab);

    document.getElementById('openAddVocabModalBtn').classList.toggle('hidden', !isVocab);
    document.getElementById('chartScriptToggle').classList.toggle('hidden', isVocab);

    document.getElementById('refEyebrow').textContent = isVocab ? '05 / KHO TỪ VỰNG' : '05 / BẢNG CHỮ';
    document.getElementById('refMainTitle').textContent = isVocab ? 'Từ vựng công khai' : 'Bảng Gojūon';
    document.getElementById('refMainDesc').textContent = isVocab
      ? 'Khám phá cách dùng từ qua ví dụ và đóng góp của người học.'
      : 'Đối chiếu âm đọc, chọn cả hàng hoặc đánh dấu từng chữ đã thuộc.';

    if (isVocab) renderVocabTab();
    else renderKanaChart();
  }

  function getFilteredVocab() {
    const query = document.getElementById('vocabSearchInput').value.trim().toLowerCase();
    const normQuery = stripVietnameseTones(query);
    const topic = document.getElementById('vocabTopicFilter').value;
    const origin = document.getElementById('vocabOriginFilter').value;

    return state.publicVocab.filter((v) => {
      if (topic !== 'all' && v.topic !== topic) return false;
      if (origin === 'seed' && !v.isSeed) return false;
      if (origin === 'community' && v.isSeed) return false;
      if (origin === 'mine' && (!state.user || v.authorId !== state.user.id)) return false;
      if (!query) return true;
      return (
        v.kana.toLowerCase().includes(query) ||
        v.kanji.toLowerCase().includes(query) ||
        v.romaji.toLowerCase().includes(query) ||
        stripVietnameseTones(v.meaning).includes(normQuery) ||
        (v.authorName && stripVietnameseTones(v.authorName).includes(normQuery))
      );
    });
  }

  let _vocabFetchSeq = 0;

  async function renderVocabTab() {
    const select = document.getElementById('vocabTopicFilter');
    const prev = select.value || 'all';

    let topicsList = state.vocabTopics && state.vocabTopics.length ? state.vocabTopics : null;
    if (!topicsList) {
      const topicCounts = new Map();
      state.publicVocab.forEach((v) => topicCounts.set(v.topic, (topicCounts.get(v.topic) || 0) + 1));
      topicsList = [...topicCounts.entries()].map(([topic, count]) => ({ topic, count }));
    }
    const totalAll = state.totalVocabCount || state.publicVocab.length;
    select.innerHTML = `<option value="all">Tất cả chủ đề (${formatNumberVi(totalAll)})</option>`;
    topicsList.forEach((t) => {
      const opt = document.createElement('option');
      opt.value = t.topic;
      opt.textContent = `${t.topic} (${formatNumberVi(t.count)})`;
      select.appendChild(opt);
    });
    if (topicsList.some((t) => t.topic === prev)) select.value = prev;

    const query = document.getElementById('vocabSearchInput').value.trim();
    const topic = select.value || 'all';
    const origin = document.getElementById('vocabOriginFilter').value || 'all';
    const pageSize = state.vocabPageSize || 16;

    let pageSlice = [];
    let totalFiltered = 0;

    if (navigator.onLine) {
      const cacheKey = `${topic}|${origin}|${query.toLowerCase()}|${state.vocabPage}|${pageSize}`;
      const cached = state.vocabPageCache && state.vocabPageCache.get(cacheKey);
      if (cached) {
        pageSlice = cached.items;
        totalFiltered = cached.total;
      } else {
        const seq = ++_vocabFetchSeq;
        try {
          const qs = new URLSearchParams({
            q: query,
            topic,
            origin,
            page: String(state.vocabPage),
            pageSize: String(pageSize)
          });
          const res = await apiFetch(`/api/vocab?${qs.toString()}`, { method: 'GET' });
          if (seq !== _vocabFetchSeq) return;
          pageSlice = res.items || [];
          totalFiltered = Number(res.total || 0);
          if (res.vocabTopics) state.vocabTopics = res.vocabTopics;
          if (res.totalVocabCount) state.totalVocabCount = res.totalVocabCount;
          mergePublicVocabItems(pageSlice);
          if (state.vocabPageCache) state.vocabPageCache.set(cacheKey, { items: pageSlice, total: totalFiltered });
        } catch (e) {
          const localFiltered = getFilteredVocab();
          totalFiltered = localFiltered.length;
          const startIdx = (state.vocabPage - 1) * pageSize;
          pageSlice = localFiltered.slice(startIdx, startIdx + pageSize);
        }
      }
    } else {
      const localFiltered = getFilteredVocab();
      totalFiltered = localFiltered.length;
      const startIdx = (state.vocabPage - 1) * pageSize;
      pageSlice = localFiltered.slice(startIdx, startIdx + pageSize);
    }

    const totalPages = Math.max(1, Math.ceil(totalFiltered / pageSize));
    if (state.vocabPage > totalPages) {
      state.vocabPage = 1;
    }

    document.getElementById('vocabDisplayCounter').textContent =
      `HIỂN THỊ ${pad2(pageSlice.length)} / ${formatNumberVi(totalFiltered)} TỪ (TRANG ${state.vocabPage}/${totalPages})`;

    const container = document.getElementById('vocabTableContainer');
    container.innerHTML = '';

    if (pageSlice.length === 0) {
      container.innerHTML =
        '<div class="surface-card" style="grid-column:1/-1; text-align:center;"><p class="screen-desc">Không tìm thấy từ vựng phù hợp bộ lọc.</p></div>';
    } else {
      pageSlice.forEach((item) => {
        const isSelected = state.selectedIds.has(item.id);
        const canDelete = Boolean(state.user && !item.isSeed && item.authorId === state.user.id);
        const nbEntry = state.notebook.find((n) => n.itemId === item.id);
        const displayJp = item.kanji || item.kana;
        const levelMatch = /^JLPT\s+(N[1-5])$/i.exec(item.topic || '');
        const badgeLabel = levelMatch ? levelMatch[1].toUpperCase() : (item.topic || 'Cơ bản');
        const readingLine = item.kanji && item.kana && item.kanji !== item.kana
          ? `${item.kana} / ${item.romaji}`
          : item.romaji;

        const card = document.createElement('div');
        card.className = `vocab-card ${isSelected ? 'is-selected' : ''}`;
        card.style.cursor = 'pointer';
        card.innerHTML = `
          <div class="vocab-card-head" style="margin-bottom:2px;">
            <span class="eyebrow-label" style="margin:0;">${escapeHtml(badgeLabel)}</span>
            <div class="row-actions" style="gap:4px;">
              <button type="button" class="btn btn-ghost btn-xs v-nb" style="padding:0 6px; height:24px;">${nbEntry ? 'Đã lưu' : 'Lưu'}</button>
              ${canDelete ? '<button type="button" class="btn btn-ghost btn-xs v-del" style="padding:0 6px; height:24px; color:var(--danger);">Xoá</button>' : ''}
            </div>
          </div>
          <span class="vocab-card-jp" style="font-size:26px; font-weight:800; line-height:1.2;">${escapeHtml(displayJp)}</span>
          <span class="vocab-card-romaji" style="font-size:13px; color:var(--muted);">${escapeHtml(readingLine)} · ${escapeHtml(item.meaning)}</span>
          <span class="vocab-card-contrib" style="font-size:12px; color:var(--muted); margin-top:4px;">Đóng góp: ${escapeHtml(item.authorName || 'Hệ thống')}</span>
        `;

        card.querySelector('.v-nb').addEventListener('click', (e) => {
          e.stopPropagation();
          saveItemToNotebook(item.id);
          renderVocabTab();
        });

        const delBtn = card.querySelector('.v-del');
        if (delBtn) {
          delBtn.addEventListener('click', async (e) => {
            e.stopPropagation();
            try {
              const res = await apiFetch(`/api/vocab/${encodeURIComponent(item.id)}`, { method: 'DELETE' });
              state.publicVocab = state.publicVocab.filter((v) => v.id !== item.id);
              state.selectedIds.delete(item.id);
              if (res.community) state.community = res.community;
              updateGlobalIndicators();
              renderVocabTab();
              showToast(`Đã xoá từ công khai "${item.kana}".`, { eyebrow: 'ĐÃ XOÁ TỪ' });
            } catch (err) {
              showToast(err.message, { eyebrow: 'LỖI' });
            }
          });
        }

        card.addEventListener('click', () => {
          speakJapanese(item.kana, 1.0);
          if (state.selectedIds.has(item.id)) state.selectedIds.delete(item.id);
          else state.selectedIds.add(item.id);
          persistSelected();
          updateGlobalIndicators();
          renderVocabTab();
        });

        container.appendChild(card);
      });
    }

    // Pagination bar matched to Figma Node 3:43 (supports large JLPT N5-N1 datasets)
    const pagBar = document.getElementById('vocabPaginationBar');
    pagBar.innerHTML = '';
    if (totalPages > 1) {
      if (state.vocabPage > 1) {
        const prevBtn = document.createElement('button');
        prevBtn.type = 'button';
        prevBtn.className = 'btn btn-ghost btn-sm';
        prevBtn.textContent = 'Trang trước';
        prevBtn.addEventListener('click', () => {
          state.vocabPage -= 1;
          renderVocabTab();
        });
        pagBar.appendChild(prevBtn);
      }

      const pages = new Set([1, totalPages, state.vocabPage]);
      for (let d = -2; d <= 2; d++) {
        const cand = state.vocabPage + d;
        if (cand >= 1 && cand <= totalPages) pages.add(cand);
      }
      const sortedPages = [...pages].sort((a, b) => a - b);

      let lastP = 0;
      sortedPages.forEach((p) => {
        if (lastP && p - lastP > 1) {
          const dots = document.createElement('span');
          dots.className = 'field-label';
          dots.style.padding = '0 4px';
          dots.textContent = '...';
          pagBar.appendChild(dots);
        }
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = `btn ${p === state.vocabPage ? 'btn-secondary' : 'btn-outline'} btn-sm`;
        btn.textContent = `Trang ${pad2(p)}`;
        btn.addEventListener('click', () => {
          state.vocabPage = p;
          renderVocabTab();
        });
        pagBar.appendChild(btn);
        lastP = p;
      });

      if (state.vocabPage < totalPages) {
        const nextBtn = document.createElement('button');
        nextBtn.type = 'button';
        nextBtn.className = 'btn btn-ghost btn-sm';
        nextBtn.textContent = 'Trang tiếp theo';
        nextBtn.addEventListener('click', () => {
          state.vocabPage += 1;
          renderVocabTab();
        });
        pagBar.appendChild(nextBtn);
      }
    }
  }

  // 5B: 3-column Gojūon Chart (Node 3:44)
  function renderKanaChart() {
    const wrapper = document.getElementById('kanaChartContainer');
    wrapper.innerHTML = '';

    const blocks = [
      { id: 'seion', count: '46 CHỮ', title: 'Âm cơ bản', cols: 5, headers: ['A', 'I', 'U', 'E', 'O'] },
      {
        id: 'dakuon',
        count: '25 CHỮ',
        title: 'Âm đục',
        cols: 5,
        headers: ['A', 'I', 'U', 'E', 'O'],
        note: 'Dấu tenten (゛) biến âm vô thanh thành hữu thanh; dấu maru (゜) dùng cho hàng は để tạo âm p.'
      },
      { id: 'yoon', count: '33 CHỮ', title: 'Âm ghép', cols: 3, headers: ['YA', 'YU', 'YO'] }
    ];

    const targetScript = state.chartScript === 'katakana' ? 'katakana' : 'hiragana';

    blocks.forEach((blk) => {
      const card = document.createElement('div');
      card.className = 'gojuon-table-card';
      card.innerHTML = `
        <div>
          <span class="eyebrow-label">${blk.count}</span>
          <h3 class="kana-group-title" style="margin-top:2px;">${blk.title}</h3>
        </div>
      `;

      const headRow = document.createElement('div');
      headRow.className = `${blk.cols === 3 ? 'gojuon-row-3' : 'gojuon-row-5'} gojuon-head-row`;
      headRow.innerHTML = `
        <span style="text-align:left;">ÂM</span>
        ${blk.headers.map((h) => `<span>${h}</span>`).join('')}
        <span>HÀNG</span>
      `;
      card.appendChild(headRow);

      state.kanaRows
        .filter((r) => r.category === blk.id)
        .forEach((row) => {
          const rowEl = document.createElement('div');
          rowEl.className = blk.cols === 3 ? 'gojuon-row-3' : 'gojuon-row-5';

          const cons = document.createElement('span');
          cons.className = 'gojuon-consonant';
          cons.textContent = ROW_CONSONANT_LABELS[row.rowKey] || row.rowKey;
          rowEl.appendChild(cons);

          const rowItems = state.kanaItems.filter((i) => i.rowKey === row.rowKey && i.script === targetScript);
          const allMas = rowItems.length > 0 && rowItems.every((i) => state.masteredIds.has(i.id));
          const allSel = rowItems.length > 0 && rowItems.every((i) => state.selectedIds.has(i.id));

          for (let slot = 0; slot < blk.cols; slot++) {
            const charObj = row.chars.find((c) => c.slot === slot);
            const pill = document.createElement('button');
            pill.type = 'button';
            if (!charObj) {
              pill.className = 'gojuon-pill is-empty';
              pill.textContent = '·';
            } else {
              const item = rowItems.find((i) => i.slot === slot);
              const isSel = item && state.selectedIds.has(item.id);
              const isMas = item && state.masteredIds.has(item.id);
              pill.className = `gojuon-pill ${isSel ? 'is-selected' : isMas ? 'is-mastered' : ''}`;
              pill.innerHTML =
                state.chartScript === 'both'
                  ? `<span class="gojuon-pill-char">${escapeHtml(charObj.hira)}/${escapeHtml(charObj.kata)}</span><span class="gojuon-pill-romaji">${escapeHtml(charObj.romaji)}</span>`
                  : `<span class="gojuon-pill-char">${escapeHtml(state.chartScript === 'katakana' ? charObj.kata : charObj.hira)}</span><span class="gojuon-pill-romaji">${escapeHtml(charObj.romaji)}</span>`;
              pill.addEventListener('click', () => {
                speakJapanese(charObj.hira);
                if (item) {
                  state.activeKanaItem = item;
                  state.activeKanaCharObj = charObj;
                  updateSelectedKanaPanel(item, charObj);
                }
              });
            }
            rowEl.appendChild(pill);
          }

          const actBtn = document.createElement('button');
          actBtn.type = 'button';
          if (allMas && !allSel) {
            actBtn.className = 'tag-pill tag-success';
            actBtn.style.border = 'none';
            actBtn.style.cursor = 'pointer';
            actBtn.style.justifyContent = 'center';
            actBtn.textContent = 'Thuộc';
          } else {
            actBtn.className = `btn ${allSel ? 'btn-secondary' : 'btn-outline'} btn-xs`;
            actBtn.textContent = allSel ? 'Đã chọn' : 'Chọn';
          }
          actBtn.addEventListener('click', () => {
            const scripts = state.chartScript === 'both' ? ['hiragana', 'katakana'] : [targetScript];
            const toToggle = state.kanaItems.filter((i) => i.rowKey === row.rowKey && scripts.includes(i.script));
            const curAll = toToggle.every((i) => state.selectedIds.has(i.id));
            toToggle.forEach((i) => (curAll ? state.selectedIds.delete(i.id) : state.selectedIds.add(i.id)));
            persistSelected();
            updateGlobalIndicators();
            renderKanaChart();
          });
          rowEl.appendChild(actBtn);
          card.appendChild(rowEl);
        });

      if (blk.note) {
        const noteDiv = document.createElement('div');
        noteDiv.className = 'grammar-note-box';
        noteDiv.style.marginTop = '6px';
        noteDiv.innerHTML = `
          <p class="grammar-note-title">GHI CHÚ NGỮ PHÁP</p>
          <p class="grammar-note-text">${escapeHtml(blk.note)}</p>
        `;
        card.appendChild(noteDiv);
      }

      wrapper.appendChild(card);
    });

    const defaultItem =
      state.activeKanaItem && state.activeKanaItem.script === targetScript
        ? state.activeKanaItem
        : state.kanaItems.find((i) => i.script === targetScript && i.romaji === 'shi') ||
          state.kanaItems.find((i) => i.script === targetScript);
    if (defaultItem) {
      state.activeKanaItem = defaultItem;
      updateSelectedKanaPanel(defaultItem, state.activeKanaCharObj || null);
    }
  }

  function updateSelectedKanaPanel(item, charObj = null) {
    const panel = document.getElementById('kanaSelectedPanel');
    if (!panel || !item) return;
    const isMas = state.masteredIds.has(item.id);
    const scriptTitle = item.script === 'katakana' ? 'Katakana' : 'Hiragana';
    const rowTitle = (item.groupLabel || '').replace(/\s*\(.*?\)/g, '').toUpperCase();

    document.getElementById('selKanaEyebrow').textContent = `CHỮ ĐANG XEM / ${rowTitle || 'GOJŪON'}`;
    document.getElementById('selKanaChar').textContent =
      state.chartScript === 'both' ? `${item.char} / ${item.pairChar}` : item.char;
    document.getElementById('selKanaReading').textContent = `${item.romaji} · ${scriptTitle}`;
    document.getElementById('selKanaExample').textContent = item.exampleJp
      ? `Dùng trong ${item.exampleJp} (${item.exampleRomaji}), nghĩa là "${item.exampleVi}".`
      : 'Chọn một chữ trong bảng để xem âm đọc và ví dụ.';

    const masterBtn = document.getElementById('selKanaMasterBtn');
    if (masterBtn) {
      masterBtn.textContent = isMas ? 'Đã thuộc' : 'Đánh dấu thuộc';
      masterBtn.className = `btn ${isMas ? 'btn-secondary' : 'btn-outline'} btn-sm`;
      masterBtn.onclick = () => {
        if (state.masteredIds.has(item.id)) state.masteredIds.delete(item.id);
        else state.masteredIds.add(item.id);
        persistMastered();
        updateGlobalIndicators();
        renderKanaChart();
        updateSelectedKanaPanel(item, charObj);
      };
    }
    const playBtn = document.getElementById('selKanaPlayBtn');
    if (playBtn) playBtn.onclick = () => speakJapanese(item.char, 1.0);
    const slowBtn = document.getElementById('selKanaSlowBtn');
    if (slowBtn) slowBtn.onclick = () => speakJapanese(item.char, 0.75);
    const detailBtn = document.getElementById('selKanaDetailBtn');
    if (detailBtn) detailBtn.onclick = () => openKanaDetailModal(item, charObj);
  }

  // Modal 3: Kana Detail (Node 3:49)
  function openKanaDetailModal(item, charObj = null) {
    const modal = document.getElementById('detailModal');
    document.getElementById('detailModalTag').textContent =
      `${item.script.toUpperCase()} / ${item.groupLabel.toUpperCase()}`;

    const hiraChar = item.script === 'hiragana' ? item.char : item.pairChar;
    const kataChar = item.script === 'katakana' ? item.char : item.pairChar;
    const isSelected = state.selectedIds.has(item.id);
    const isMastered = state.masteredIds.has(item.id);

    const noteText =
      item.note ||
      state.kanaNotes[item.char] ||
      `Đọc ${item.char} là "${item.romaji}". Luyện đối chiếu song song Hiragana (${hiraChar}) và Katakana (${kataChar}).`;

    const body = document.getElementById('detailModalBody');
    body.innerHTML = `
      <div class="kana-dual-boxes">
        <div class="kana-specimen-half hira-half">
          <span class="field-label" style="color:inherit;">HIRAGANA</span>
          <span class="kana-half-char">${escapeHtml(hiraChar)}</span>
        </div>
        <div class="kana-specimen-half kata-half">
          <span class="field-label" style="color:inherit;">KATAKANA</span>
          <span class="kana-half-char">${escapeHtml(kataChar)}</span>
        </div>
      </div>

      <div class="grammar-note-box">
        <p class="grammar-note-title">GHI CHÚ NGỮ PHÁP</p>
        <p class="grammar-note-text">${escapeHtml(noteText)}</p>
      </div>

      <div style="display:flex; align-items:center; justify-content:space-between; gap:10px;">
        <div style="display:flex; align-items:baseline; gap:8px;">
          <strong style="font-family:var(--font-jp); font-size:20px;">${escapeHtml(item.exampleJp)}</strong>
          <span style="font-size:13px; color:var(--muted);">${escapeHtml(item.exampleRomaji)} · ${escapeHtml(item.exampleVi)}</span>
        </div>
        <button type="button" class="btn btn-outline btn-xs" id="mdPlayWordSlow">Nghe 0.75x</button>
      </div>

      <div class="row-actions">
        <button type="button" class="btn btn-primary btn-md" id="mdToggleSelBtn">
          ${isSelected ? 'Đã có trong bộ ôn' : 'Thêm vào bộ ôn'}
        </button>
        <button type="button" class="btn btn-secondary btn-md" id="mdToggleMasBtn">
          ${isMastered ? 'Đã thuộc chữ này' : 'Đánh dấu đã thuộc'}
        </button>
      </div>
    `;

    body.querySelector('#mdPlayWordSlow').addEventListener('click', () => speakJapanese(item.exampleJp, 0.75));
    body.querySelector('#mdToggleSelBtn').addEventListener('click', () => {
      if (state.selectedIds.has(item.id)) state.selectedIds.delete(item.id);
      else state.selectedIds.add(item.id);
      persistSelected();
      updateGlobalIndicators();
      renderKanaChart();
      openKanaDetailModal(item, charObj);
    });
    body.querySelector('#mdToggleMasBtn').addEventListener('click', async () => {
      const nextMas = !state.masteredIds.has(item.id);
      if (nextMas) state.masteredIds.add(item.id);
      else state.masteredIds.delete(item.id);

      if (!state.user) {
        localStorage.setItem(LOCAL_KEYS.GUEST_MASTERED, JSON.stringify([...state.masteredIds]));
      } else if (navigator.onLine) {
        apiFetch('/api/progress/mastered', {
          method: 'POST',
          body: JSON.stringify({ itemId: item.id, mastered: nextMas })
        })
          .then((res) => {
            applyUserBundle(res);
            handleNewBadgesNotification(res.newBadges);
            updateGlobalIndicators();
          })
          .catch(() => {});
      }
      updateGlobalIndicators();
      renderKanaChart();
      openKanaDetailModal(item, charObj);
    });

    modal.classList.remove('hidden');
  }

  // ================= TAB 6: TIẾN ĐỘ & XẾP HẠNG (Node 3:45) =================
  function renderMotivationTab() {
    updateNetworkAndOfflineUI();

    const curStreak = state.user ? state.user.currentStreak || 0 : 0;
    const bestStreak = state.user ? state.user.longestStreak || 0 : 0;
    document.getElementById('motCurrentStreak').textContent = `${pad2(curStreak)} ngày`;
    document.getElementById('motLongestStreak').textContent = `KỶ LỤC ${pad2(bestStreak)} NGÀY`;

    // 7-day chart T2..CN
    const barsEl = document.getElementById('weekActivityBars');
    barsEl.innerHTML = '';
    const dayLabels = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7'];
    const days = [];
    for (let i = 6; i >= 0; i--) {
      const d = new Date();
      d.setDate(d.getDate() - i);
      const key = d.toISOString().slice(0, 10);
      days.push({
        key,
        lbl: dayLabels[d.getDay()],
        xp: (state.studyDays && state.studyDays[key]) || 0,
        isToday: i === 0
      });
    }
    const maxXp = Math.max(40, ...days.map((d) => d.xp));
    days.forEach((d) => {
      const pct = d.xp === 0 ? 6 : Math.max(14, Math.round((d.xp / maxXp) * 100));
      const col = document.createElement('div');
      col.className = `week-col ${d.isToday ? 'is-today' : ''}`;
      col.innerHTML = `
        <span class="week-val">${d.xp}</span>
        <div class="week-track">
          <div class="week-fill" style="height:${pct}%"></div>
        </div>
        <span class="week-day">${d.lbl}</span>
      `;
      barsEl.appendChild(col);
    });

    // Badges 2-column grid
    const earnedSet = new Set(state.earnedBadges.map((b) => b.code));
    document.getElementById('earnedBadgesCountText').textContent =
      `${earnedSet.size} / ${state.badgeDefinitions.length} ĐÃ MỞ`;
    const badgesGrid = document.getElementById('badgesGridContainer');
    badgesGrid.innerHTML = '';
    state.badgeDefinitions.forEach((b) => {
      const unlocked = earnedSet.has(b.code);
      const card = document.createElement('div');
      card.className = `badge-item-card ${unlocked ? 'is-unlocked' : ''}`;
      card.innerHTML = `
        <span class="badge-tier-text">${escapeHtml(b.tier)}</span>
        <span class="badge-name-text">${escapeHtml(b.title)}</span>
        <span class="badge-desc-text">${escapeHtml(b.description)}</span>
      `;
      badgesGrid.appendChild(card);
    });

    // Top 15 Leaderboard
    const lbContainer = document.getElementById('leaderboardTableContainer');
    lbContainer.innerHTML = '';
    if (state.leaderboard.length === 0) {
      lbContainer.innerHTML =
        '<div class="lb-table-row"><span>--</span><span>Hãy đăng ký tài khoản để ghi danh lên bảng xếp hạng</span><span style="text-align:right;">0</span></div>';
    } else {
      state.leaderboard.forEach((row) => {
        const isMe = Boolean(state.user && state.user.id === row.userId);
        const div = document.createElement('div');
        div.className = `lb-table-row ${isMe ? 'is-me' : ''}`;
        div.innerHTML = `
          <span style="font-weight:700;">${pad2(row.rank)}</span>
          <span>${escapeHtml(row.displayName)}${isMe ? ' · Bạn' : ''}</span>
          <span style="text-align:right; font-weight:700;">${formatNumberVi(row.xp)}</span>
        `;
        lbContainer.appendChild(div);
      });
    }
  }

  // ================= AUTH MODAL (Node 3:47) =================
  function openAuthModal(mode = 'login', customNotice = '') {
    document.getElementById('authErrorBox').classList.add('hidden');
    setAuthMode(mode);
    document.getElementById('authNoticeText').textContent =
      customNotice || 'Đồng bộ sổ tay và giữ tiến độ học trên mọi thiết bị.';
    document.getElementById('authModal').classList.remove('hidden');
  }

  function closeAuthModal() {
    document.getElementById('authModal').classList.add('hidden');
    state.pendingOpenVocabAfterAuth = false;
  }

  function setAuthMode(mode) {
    const isReg = mode === 'register';
    document.querySelectorAll('#authModeTabs .seg-btn').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.authMode === mode);
    });
    document.getElementById('loginForm').classList.toggle('hidden', isReg);
    document.getElementById('registerForm').classList.toggle('hidden', !isReg);
    document.getElementById('authErrorBox').classList.add('hidden');
  }

  // ================= EVENT BINDINGS =================
  function bindEvents() {
    document.getElementById('brandHome').addEventListener('click', () => switchTab('lessons'));

    document.querySelectorAll('.subnav-tab').forEach((btn) => {
      btn.addEventListener('click', () => switchTab(btn.dataset.tab));
    });
    document.querySelectorAll('.mobile-nav-btn').forEach((btn) => {
      btn.addEventListener('click', () => switchTab(btn.dataset.tab));
    });

    // 4-speed Segmented Control
    document.querySelectorAll('#speedSegmentedControl .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const sp = parseFloat(btn.dataset.speed) || 1.0;
        state.audioSpeed = sp;
        localStorage.setItem(LOCAL_KEYS.AUDIO_SPEED, String(sp));
        document.querySelectorAll('#speedSegmentedControl .seg-btn').forEach((b) =>
          b.classList.toggle('active', b === btn)
        );
        showToast(`Đã chuyển tốc độ phát âm mặc định sang ${sp}x.`, { eyebrow: 'TỐC ĐỘ NGHE' });
      });
    });

    // Quick Dictionary
    document.getElementById('openQuickDictBtn').addEventListener('click', () => openQuickLookup(null, ''));
    document.getElementById('closeQuickDictModalBtn').addEventListener('click', () =>
      document.getElementById('quickDictModal').classList.add('hidden')
    );
    document.getElementById('quickDictSearchInput').addEventListener('input', (e) => {
      document.getElementById('quickDictSelectedWordBox').classList.add('hidden');
      renderQuickDictSearchResults(e.target.value, null);
    });

    // Online / Offline
    window.addEventListener('online', () => {
      updateNetworkAndOfflineUI();
      flushOfflineQueue();
    });
    window.addEventListener('offline', updateNetworkAndOfflineUI);

    // Reminder strip
    document.getElementById('reminderStartSrsBtn').addEventListener('click', () => {
      document.getElementById('dailyReminderBanner').classList.add('hidden');
      state.fcDeckSource = getDueSrsItems().length > 0 ? 'due' : 'selected';
      document.getElementById('fcDeckSourceSelect').value = state.fcDeckSource;
      state.srsSubView = 'deck';
      switchTab('flashcard');
    });
    document.getElementById('dismissReminderBtn').addEventListener('click', () =>
      document.getElementById('dailyReminderBanner').classList.add('hidden')
    );

    // Theme toggle
    document.getElementById('themeToggleBtn').addEventListener('click', () => {
      const html = document.documentElement;
      const next = html.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      html.setAttribute('data-theme', next);
      localStorage.setItem(LOCAL_KEYS.THEME, next);
      updateGlobalIndicators();
    });

    // Selection bar
    document.getElementById('clearSelectionBtn').addEventListener('click', () => {
      state.selectedIds.clear();
      persistSelected();
      updateGlobalIndicators();
      if (state.activeTab === 'lessons') renderLessonsTab();
      if (state.activeTab === 'reference') renderReferenceTab();
      showToast('Đã xoá toàn bộ mục đang chọn.', { eyebrow: 'BỘ CHỌN' });
    });
    document.getElementById('goFlashcardBtn').addEventListener('click', () => {
      state.fcDeckSource = 'selected';
      document.getElementById('fcDeckSourceSelect').value = 'selected';
      state.srsSubView = 'deck';
      switchTab('flashcard');
    });
    document.getElementById('goQuizBtn').addEventListener('click', () => switchTab('exercises'));

    // Tab 1: Hero & Mode Switch
    document.getElementById('heroContinueBtn').addEventListener('click', () => {
      const nextLes = state.lessons.find((l) => !state.completedLessons.has(l.id)) || state.lessons[0];
      if (nextLes) {
        const items = getItemsForLesson(nextLes);
        state.selectedIds.clear();
        items.forEach((it) => state.selectedIds.add(it.id));
        persistSelected();
        updateGlobalIndicators();
      }
      switchTab('flashcard');
    });
    document.getElementById('heroSwitchSelectorBtn').addEventListener('click', () => setLessonHubMode('custom'));
    document.getElementById('heroSpecimenCard').addEventListener('click', () => speakJapanese('あ、い、う'));

    document.querySelectorAll('.lesson-mode-switch .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => setLessonHubMode(btn.dataset.hubMode));
    });

    document.querySelectorAll('#sourceFilterGroup .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.selectorSource = btn.dataset.source;
        document.querySelectorAll('#sourceFilterGroup .seg-btn').forEach((b) =>
          b.classList.toggle('active', b === btn)
        );
        renderCustomSelector();
      });
    });

    // Tab 2: Flashcard SRS & Notebook
    document.querySelectorAll('#srsSubTabToggle .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.srsSubView = btn.dataset.srsView;
        document.querySelectorAll('#srsSubTabToggle .seg-btn').forEach((b) =>
          b.classList.toggle('active', b === btn)
        );
        renderFlashcardSection();
      });
    });

    document.getElementById('studyNotebookDueBtn').addEventListener('click', () => {
      const due = getDueSrsItems();
      state.fcDeckSource = due.length > 0 ? 'due' : 'notebook';
      document.getElementById('fcDeckSourceSelect').value = state.fcDeckSource;
      state.srsSubView = 'deck';
      document.querySelectorAll('#srsSubTabToggle .seg-btn').forEach((b) =>
        b.classList.toggle('active', b.dataset.srsView === 'deck')
      );
      rebuildFlashcardDeck();
      renderFlashcardSection();
    });

    document.getElementById('fcDeckSourceSelect').addEventListener('change', (e) => {
      state.fcDeckSource = e.target.value;
      rebuildFlashcardDeck();
      renderFlashcard();
    });
    document.getElementById('fcFrontMode').addEventListener('change', (e) => {
      state.fcFrontMode = e.target.value;
      state.fcFlipped = false;
      renderFlashcard();
    });
    document.getElementById('fcAutoAudioRow').addEventListener('click', () => {
      state.fcAutoAudio = !state.fcAutoAudio;
      renderFlashcard();
    });
    document.getElementById('fcShuffleBtn').addEventListener('click', () => {
      state.fcShuffled = !state.fcShuffled;
      rebuildFlashcardDeck();
      renderFlashcard();
    });
    document.getElementById('fcOnlyUnmasteredBtn').addEventListener('click', () => {
      state.fcOnlyUnmastered = !state.fcOnlyUnmastered;
      rebuildFlashcardDeck();
      renderFlashcard();
    });

    document.getElementById('fcSpeakFrontBtn').addEventListener('click', () => {
      const c = getCurrentFlashcard();
      if (c) speakJapanese(c.type === 'kana' ? c.char : c.kana, 1.0);
    });
    document.getElementById('fcSpeakSlowBtn').addEventListener('click', () => {
      const c = getCurrentFlashcard();
      if (c) speakJapanese(c.type === 'kana' ? c.char : c.kana, 0.75);
    });
    document.getElementById('fcSpeakBackBtn').addEventListener('click', () => {
      const c = getCurrentFlashcard();
      if (c) speakJapanese(c.type === 'kana' ? c.char : c.kana, 1.0);
    });
    document.getElementById('fcSpeakBackSlowBtn').addEventListener('click', () => {
      const c = getCurrentFlashcard();
      if (c) speakJapanese(c.type === 'kana' ? c.char : c.kana, 0.75);
    });
    document.getElementById('fcSpeakExampleBtn').addEventListener('click', () => {
      const c = getCurrentFlashcard();
      if (!c) return;
      speakJapanese(c.type === 'kana' ? c.exampleJp : (c.example || c.kana).split('(')[0].trim());
    });
    document.getElementById('fcSaveNotebookBtn').addEventListener('click', () => {
      const c = getCurrentFlashcard();
      if (c) saveItemToNotebook(c.id);
    });
    document.getElementById('fcBackSaveNbBtn').addEventListener('click', () => {
      const c = getCurrentFlashcard();
      if (c) saveItemToNotebook(c.id);
    });

    document.querySelectorAll('[data-srs-grade]').forEach((btn) => {
      btn.addEventListener('click', () => gradeCurrentSrsCard(parseInt(btn.dataset.srsGrade, 10)));
    });
    document.getElementById('fcPrevBtn').addEventListener('click', () => {
      if (!state.fcDeck.length) return;
      state.fcFlipped = false;
      state.fcIndex = (state.fcIndex - 1 + state.fcDeck.length) % state.fcDeck.length;
      renderFlashcard();
    });
    document.getElementById('fcNextBtn').addEventListener('click', () => {
      if (!state.fcDeck.length) return;
      state.fcFlipped = false;
      state.fcIndex = (state.fcIndex + 1) % state.fcDeck.length;
      renderFlashcard();
    });
    document.getElementById('fcPickStarterBtn').addEventListener('click', () => {
      setLessonHubMode('custom');
      switchTab('lessons');
    });
    document.getElementById('fcOpenPublicVocabBtn').addEventListener('click', () => {
      state.refSubView = 'vocab';
      switchTab('reference');
    });
    const heroJumpVocab = document.getElementById('heroJumpVocabBtn');
    if (heroJumpVocab) {
      heroJumpVocab.addEventListener('click', () => {
        state.refSubView = 'vocab';
        switchTab('reference');
      });
    }
    const toggleSrsOpt = document.getElementById('toggleSrsOptionsBtn');
    const srsOptPanel = document.getElementById('srsOptionsPanel');
    if (toggleSrsOpt && srsOptPanel) {
      toggleSrsOpt.addEventListener('click', () => {
        srsOptPanel.classList.toggle('hidden');
      });
    }
    const fcFlipFrontBtn = document.getElementById('fcFlipFrontBtn');
    if (fcFlipFrontBtn) {
      fcFlipFrontBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        toggleFlipFlashcard();
      });
    }
    const flashcardScene = document.getElementById('flashcardEl');
    if (flashcardScene) {
      flashcardScene.addEventListener('click', (e) => {
        if (e.target.closest('button, .lookup-token')) return;
        toggleFlipFlashcard();
      });
    }
    const toggleQuizAdv = document.getElementById('toggleQuizAdvancedBtn');
    const quizAdvBox = document.getElementById('quizAdvancedBox');
    if (toggleQuizAdv && quizAdvBox) {
      toggleQuizAdv.addEventListener('click', () => {
        quizAdvBox.classList.toggle('hidden');
      });
    }
    document.querySelectorAll('#quizQuickModeSeg .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const mode = btn.dataset.qmode;
        const sel = document.getElementById('quizModeSelect');
        if (sel && mode) sel.value = mode;
        document.querySelectorAll('#quizQuickModeSeg .seg-btn').forEach((b) =>
          b.classList.toggle('active', b === btn)
        );
      });
    });

    document.getElementById('nbSearchInput').addEventListener('input', renderNotebookList);
    document.getElementById('nbStatusFilter').addEventListener('change', renderNotebookList);
    document.getElementById('nbSortSelect').addEventListener('change', renderNotebookList);

    // Tab 3: Interactive Exercises
    document.querySelectorAll('#quizCountSegmented .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.quizCountSetting = parseInt(btn.dataset.qcount, 10) || 10;
        document.querySelectorAll('#quizCountSegmented .seg-btn').forEach((b) =>
          b.classList.toggle('active', b === btn)
        );
      });
    });
    document.querySelectorAll('#quizTimerSegmented .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.quizTimerSetting = parseInt(btn.dataset.qtimer, 10) || 0;
        document.querySelectorAll('#quizTimerSegmented .seg-btn').forEach((b) =>
          b.classList.toggle('active', b === btn)
        );
      });
    });

    document.getElementById('quizChangeSourceBtn').addEventListener('click', () => {
      setLessonHubMode('custom');
      switchTab('lessons');
    });
    document.getElementById('startQuizBtn').addEventListener('click', () => startQuiz());
    document.getElementById('startMatchingDirectBtn').addEventListener('click', () => startMatchingExercise());
    document.getElementById('matchingRestartBtn').addEventListener('click', () => startMatchingExercise());
    document.getElementById('matchingQuitBtn').addEventListener('click', () => showQuizSetup());
    document.getElementById('quizQuitBtn').addEventListener('click', () => showQuizSetup());

    document.getElementById('quizSpeakNormalBtn').addEventListener('click', () => {
      const q = state.quizQuestions[state.quizIndex];
      if (q && q.audioText) speakJapanese(q.audioText, 1.0);
    });
    document.getElementById('quizSpeakSlowBtn').addEventListener('click', () => {
      const q = state.quizQuestions[state.quizIndex];
      if (q && q.audioText) speakJapanese(q.audioText, 0.75);
    });
    document.getElementById('quizTypingForm').addEventListener('submit', (e) => {
      e.preventDefault();
      if (state.quizAnswered) nextQuizQuestion();
      else submitTypingAnswer(document.getElementById('quizTypingInput').value, false);
    });
    document.getElementById('quizSkipQuestionBtn').addEventListener('click', () => submitTypingAnswer('', true));
    document.getElementById('quizNextQuestionBtn').addEventListener('click', () => nextQuizQuestion());
    document.getElementById('quizSaveToNotebookBtn').addEventListener('click', () => {
      const q = state.quizQuestions[state.quizIndex];
      if (q && q.item && q.item.type !== 'grammar') saveItemToNotebook(q.item.id);
    });

    document.getElementById('retryQuizBtn').addEventListener('click', () => startQuiz());
    document.getElementById('backToQuizSetupBtn').addEventListener('click', () => showQuizSetup());
    document.getElementById('retryWrongQuizBtn').addEventListener('click', () => {
      if (state.quizMistakes.length > 0) startQuiz(state.quizMistakes.map((m) => m.item));
    });
    document.getElementById('studyWrongFlashcardBtn').addEventListener('click', () => {
      if (state.quizMistakes.length > 0) {
        state.srsSubView = 'deck';
        rebuildFlashcardDeck(state.quizMistakes.map((m) => m.item));
        switchTab('flashcard', { preserveDeck: true });
      }
    });

    // Tab 4: 4 Skills
    document.querySelectorAll('#fourSkillsNav .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.activeSkillView = btn.dataset.skillView;
        document.querySelectorAll('#fourSkillsNav .seg-btn').forEach((b) =>
          b.classList.toggle('active', b === btn)
        );
        renderActiveSkillView();
      });
    });

    document.getElementById('skillListenPlay100').addEventListener('click', () => {
      if (state.skillListenCurrent) {
        speakJapanese(state.skillListenCurrent.type === 'vocab' ? state.skillListenCurrent.kana : state.skillListenCurrent.char, 1.0);
      }
    });
    document.getElementById('skillListenPlay075').addEventListener('click', () => {
      if (state.skillListenCurrent) {
        speakJapanese(state.skillListenCurrent.type === 'vocab' ? state.skillListenCurrent.kana : state.skillListenCurrent.char, 0.75);
      }
    });
    document.getElementById('skillListenNextBtn').addEventListener('click', generateSkillListeningQuestion);

    document.getElementById('prevSpeakingItemBtn').addEventListener('click', () => {
      state.speakingIdx = (state.speakingIdx - 1 + state.speakingItems.length) % state.speakingItems.length;
      renderSpeakingPractice();
    });
    document.getElementById('nextSpeakingItemBtn').addEventListener('click', () => {
      state.speakingIdx = (state.speakingIdx + 1) % state.speakingItems.length;
      renderSpeakingPractice();
    });
    document.getElementById('speakingPlaySampleBtn').addEventListener('click', () => {
      const it = state.speakingItems[state.speakingIdx % state.speakingItems.length];
      if (it) speakJapanese(it.jp, 1.0);
    });
    document.getElementById('speakingPlaySlowBtn').addEventListener('click', () => {
      const it = state.speakingItems[state.speakingIdx % state.speakingItems.length];
      if (it) speakJapanese(it.jp, 0.75);
    });
    document.getElementById('speakingRecordBtn').addEventListener('click', startVoiceRecording);
    document.getElementById('speakingStopBtn').addEventListener('click', stopVoiceRecording);
    document.getElementById('speakingPlayRecordedBtn').addEventListener('click', () => {
      const audioEl = document.getElementById('speakingRecordedAudio');
      if (audioEl.src) audioEl.play();
    });
    document.getElementById('markSpeakingDoneBtn').addEventListener('click', () => {
      recordSkillPracticed('speaking');
      showToast('Đã ghi nhận hoàn thành luyện kỹ năng Nói (+8 XP).', { eyebrow: 'LUYỆN NÓI' });
    });

    document.getElementById('readingLessonSelect').addEventListener('change', (e) => {
      state.readingLessonIdx = parseInt(e.target.value, 10) || 0;
      renderReadingPractice();
    });
    document.getElementById('readingPlayAllNormalBtn').addEventListener('click', () => {
      const les = state.lessons[state.readingLessonIdx] || state.lessons[0];
      if (!les) return;
      const full = (les.dialogue || []).map((l) => (l.tokens || []).map((t) => t.jp).join('')).join('。');
      speakJapanese(full, 1.0);
    });
    document.getElementById('readingPlayAllSlowBtn').addEventListener('click', () => {
      const les = state.lessons[state.readingLessonIdx] || state.lessons[0];
      if (!les) return;
      const full = (les.dialogue || []).map((l) => (l.tokens || []).map((t) => t.jp).join('')).join('。');
      speakJapanese(full, 0.75);
    });
    document.getElementById('readingWordPlayBtn').addEventListener('click', () => {
      if (state.readingCurrentToken) speakJapanese(state.readingCurrentToken.jp, 1.0);
    });
    document.getElementById('readingWordSlowBtn').addEventListener('click', () => {
      if (state.readingCurrentToken) speakJapanese(state.readingCurrentToken.jp, 0.75);
    });
    document.getElementById('readingWordSaveNbBtn').addEventListener('click', () => {
      if (!state.readingCurrentToken) return;
      const matched = findExactItemByJapanese(state.readingCurrentToken.jp);
      if (matched) saveItemToNotebook(matched.id);
      else openQuickLookup(state.readingCurrentToken);
    });
    document.getElementById('markReadingDoneBtn').addEventListener('click', async () => {
      const lesson = state.lessons[state.readingLessonIdx] || state.lessons[0];
      if (!lesson) return;
      const alreadyDone = state.completedLessons.has(lesson.id);
      const hasNext = state.readingLessonIdx < state.lessons.length - 1;

      if (alreadyDone && hasNext) {
        state.readingLessonIdx += 1;
        renderReadingPractice();
        return;
      }

      state.completedLessons.add(lesson.id);
      if (state.user && navigator.onLine) {
        try {
          const res = await apiFetch(`/api/lessons/${encodeURIComponent(lesson.id)}/complete`, { method: 'POST' });
          applyUserBundle(res);
          handleNewBadgesNotification(res.newBadges);
        } catch (e) {}
      }
      await recordSkillPracticed('reading');
      updateGlobalIndicators();
      renderReadingPractice();

      showToast(
        hasNext ? `Đã hoàn thành "${lesson.title}" (+8 XP).` : `Bạn đã đọc xong toàn bộ ${state.lessons.length} bài đọc (+8 XP).`,
        {
          eyebrow: 'LUYỆN ĐỌC HOÀN TẤT',
          actionLabel: hasNext ? 'Sang bài tiếp' : undefined,
          onAction: hasNext
            ? () => {
                state.readingLessonIdx += 1;
                renderReadingPractice();
              }
            : undefined
        }
      );
    });

    document.querySelectorAll('#writingGuideSegmented .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.writingGuideVisible = btn.dataset.guide === 'show';
        document.querySelectorAll('#writingGuideSegmented .seg-btn').forEach((b) =>
          b.classList.toggle('active', b === btn)
        );
        document.getElementById('writingGuideChar').style.visibility = state.writingGuideVisible ? 'visible' : 'hidden';
      });
    });
    document.getElementById('writingPrevCharBtn').addEventListener('click', () => {
      state.writingCharIdx = Math.max(0, state.writingCharIdx - 1);
      renderWritingPractice();
    });
    document.getElementById('writingNextCharBtn').addEventListener('click', () => {
      state.writingCharIdx += 1;
      renderWritingPractice();
    });
    document.getElementById('writingClearCanvasBtn').addEventListener('click', clearWritingCanvas);
    document.getElementById('markWritingDoneBtn').addEventListener('click', () => {
      const ch = document.getElementById('writingGuideChar').textContent;
      speakJapanese(ch, 1.0);
      recordSkillPracticed('writing');
      showToast(`Đã kiểm tra nét chữ "${ch}" (+8 XP).`, { eyebrow: 'LUYỆN VIẾT' });
      state.writingCharIdx += 1;
      renderWritingPractice();
    });
    document.getElementById('writingNextDictationBtn').addEventListener('click', pickNextWritingDictation);
    document.getElementById('writingDictationForm').addEventListener('submit', (e) => {
      e.preventDefault();
      const target = state.writingDictationItem;
      if (!target) return;
      const val = document.getElementById('writingDictationInput').value.trim().toLowerCase();
      if (!val) return;
      const ok = val === target.char.toLowerCase() || target.acceptedRomaji.map((r) => r.toLowerCase()).includes(val);
      const fb = document.getElementById('writingDictationFeedback');
      if (ok) {
        recordSkillPracticed('writing');
        fb.textContent = `Chính xác! ${target.char} (${target.romaji}) — Ví dụ: ${target.exampleJp} (${target.exampleVi}).`;
        setTimeout(pickNextWritingDictation, 900);
      } else {
        fb.textContent = `Chưa khớp. Chữ đúng là: ${target.char} (${target.romaji}).`;
      }
    });

    // Tab 5: Reference
    document.querySelectorAll('#refSubTabToggle .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.refSubView = btn.dataset.refView;
        document.querySelectorAll('#refSubTabToggle .seg-btn').forEach((b) =>
          b.classList.toggle('active', b === btn)
        );
        renderReferenceTab();
      });
    });
    document.querySelectorAll('#chartScriptToggle .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.chartScript = btn.dataset.chartScript;
        document.querySelectorAll('#chartScriptToggle .seg-btn').forEach((b) =>
          b.classList.toggle('active', b === btn)
        );
        renderKanaChart();
      });
    });

    let _vocabSearchTimer = null;
    document.getElementById('vocabSearchInput').addEventListener('input', () => {
      state.vocabPage = 1;
      clearTimeout(_vocabSearchTimer);
      _vocabSearchTimer = setTimeout(() => renderVocabTab(), 220);
    });
    document.getElementById('vocabTopicFilter').addEventListener('change', () => {
      state.vocabPage = 1;
      renderVocabTab();
    });
    document.getElementById('vocabOriginFilter').addEventListener('change', () => {
      state.vocabPage = 1;
      renderVocabTab();
    });
    document.getElementById('refreshPublicVocabBtn').addEventListener('click', async () => {
      if (state.vocabPageCache) state.vocabPageCache.clear();
      await renderVocabTab();
      showToast('Đã làm mới kho từ vựng công khai.', { eyebrow: 'KHO TỪ VỰNG' });
    });
    document.getElementById('selectFilteredVocabBtn').addEventListener('click', () => {
      const filtered = getFilteredVocab();
      const targetList = filtered.length > 200
        ? filtered.slice((state.vocabPage - 1) * state.vocabPageSize, state.vocabPage * state.vocabPageSize)
        : filtered;
      const allAlready = targetList.length > 0 && targetList.every((v) => state.selectedIds.has(v.id));
      targetList.forEach((v) => (allAlready ? state.selectedIds.delete(v.id) : state.selectedIds.add(v.id)));
      persistSelected();
      updateGlobalIndicators();
      renderVocabTab();
      if (filtered.length > 200) {
        showToast(
          `${allAlready ? 'Đã bỏ chọn' : 'Đã chọn'} ${targetList.length} từ trong trang hiện tại (lọc ít hơn 200 từ để chọn cả danh sách).`,
          { eyebrow: 'CHỌN TỪ VỰNG' }
        );
      }
    });

    // Tab 6: Motivation, Reminder, Offline
    document.getElementById('saveReminderBtn').addEventListener('click', async () => {
      const reminderTime = document.getElementById('reminderTimeInput').value || '20:30';
      if ('Notification' in window && Notification.permission === 'default') {
        try {
          await Notification.requestPermission();
        } catch (e) {}
      }
      localStorage.setItem(LOCAL_KEYS.REMINDER_LOCAL, JSON.stringify({ reminderTime, reminderEnabled: true }));
      if (state.user && navigator.onLine) {
        try {
          const res = await apiFetch('/api/settings/reminder', {
            method: 'PUT',
            body: JSON.stringify({ reminderTime, reminderEnabled: true })
          });
          if (res.user) state.user = res.user;
        } catch (e) {}
      }
      showToast(`Đã hẹn giờ nhắc học hàng ngày lúc ${reminderTime}.`, { eyebrow: 'NHẮC HỌC' });
    });

    document.getElementById('downloadOfflinePackBtn').addEventListener('click', downloadOfflinePackage);
    document.getElementById('syncOfflineNowBtn').addEventListener('click', flushOfflineQueue);
    document.getElementById('clearOfflinePackBtn').addEventListener('click', clearOfflinePackage);
    document.getElementById('refreshLeaderboardBtn').addEventListener('click', async () => {
      try {
        const res = await apiFetch('/api/leaderboard', { method: 'GET' });
        state.leaderboard = res.leaderboard || [];
        renderMotivationTab();
        showToast('Đã cập nhật bảng xếp hạng cộng đồng.', { eyebrow: 'BẢNG XẾP HẠNG' });
      } catch (err) {
        showToast(err.message);
      }
    });

    // Auth Modal
    document.getElementById('openLoginBtn').addEventListener('click', () => openAuthModal('login'));
    document.getElementById('openRegisterBtn').addEventListener('click', () => openAuthModal('register'));
    document.getElementById('closeAuthModalBtn').addEventListener('click', closeAuthModal);
    document.getElementById('cancelRegisterBtn').addEventListener('click', closeAuthModal);
    document.getElementById('switchToRegInlineBtn').addEventListener('click', () => setAuthMode('register'));
    document.querySelectorAll('#authModeTabs .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => setAuthMode(btn.dataset.authMode));
    });

    document.getElementById('loginForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const submitBtn = e.target.querySelector('button[type="submit"]');
      if (submitBtn && submitBtn.disabled) return;
      const origText = submitBtn ? submitBtn.textContent : '';
      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent = 'Đang đăng nhập...';
      }
      const username = document.getElementById('loginUsername').value.trim();
      const password = document.getElementById('loginPassword').value;
      try {
        const data = await apiFetch('/api/auth/login', {
          method: 'POST',
          body: JSON.stringify({ username, password })
        });
        e.target.reset();
        const openNext = state.pendingOpenVocabAfterAuth;
        closeAuthModal();
        applyUserBundle(data);
        initReminderSettingsUI();
        updateGlobalIndicators();
        switchTab(state.activeTab);
        showToast(`Chào mừng ${data.user.displayName} quay trở lại.`, { eyebrow: 'ĐÃ ĐĂNG NHẬP' });
        if (openNext) document.getElementById('addVocabModal').classList.remove('hidden');
      } catch (err) {
        document.getElementById('authErrorText').textContent = err.message;
        document.getElementById('authErrorBox').classList.remove('hidden');
      } finally {
        if (submitBtn) {
          submitBtn.disabled = false;
          submitBtn.textContent = origText;
        }
      }
    });

    document.getElementById('registerForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const submitBtn = e.target.querySelector('button[type="submit"]');
      if (submitBtn && submitBtn.disabled) return;
      const origText = submitBtn ? submitBtn.textContent : '';
      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent = 'Đang tạo tài khoản...';
      }
      const username = document.getElementById('regUsername').value.trim();
      const displayName = document.getElementById('regDisplayName').value.trim();
      const password = document.getElementById('regPassword').value;
      try {
        const data = await apiFetch('/api/auth/register', {
          method: 'POST',
          body: JSON.stringify({
            username,
            displayName,
            password,
            guestMasteredIds: [...state.masteredIds],
            guestSelectedIds: [...state.selectedIds]
          })
        });
        e.target.reset();
        const openNext = state.pendingOpenVocabAfterAuth;
        closeAuthModal();
        applyUserBundle(data);
        initReminderSettingsUI();
        updateGlobalIndicators();
        switchTab(state.activeTab);
        showToast(`Tài khoản "${data.user.displayName}" đã sẵn sàng.`, { eyebrow: 'ĐĂNG KÝ THÀNH CÔNG' });
        if (openNext) document.getElementById('addVocabModal').classList.remove('hidden');
      } catch (err) {
        document.getElementById('authErrorText').textContent = err.message;
        document.getElementById('authErrorBox').classList.remove('hidden');
      } finally {
        if (submitBtn) {
          submitBtn.disabled = false;
          submitBtn.textContent = origText;
        }
      }
    });

    document.getElementById('logoutBtn').addEventListener('click', async () => {
      try {
        await apiFetch('/api/auth/logout', { method: 'POST' });
      } catch (e) {}
      state.user = null;
      state.completedLessons.clear();
      state.earnedBadges = [];
      state.studyDays = {};
      loadGuestLocalState();
      updateGlobalIndicators();
      switchTab(state.activeTab);
      showToast('Đã đăng xuất khỏi tài khoản.', { eyebrow: 'TÀI KHOẢN' });
    });

    // Add Public Vocab Modal
    const addVocabModal = document.getElementById('addVocabModal');
    document.getElementById('openAddVocabModalBtn').addEventListener('click', () => {
      if (!state.user) {
        state.pendingOpenVocabAfterAuth = true;
        openAuthModal('login', 'Đăng nhập tài khoản để đóng góp từ vựng mới vào kho công khai.');
        return;
      }
      document.getElementById('addVocabErrorBox').classList.add('hidden');
      addVocabModal.classList.remove('hidden');
    });
    document.getElementById('closeAddVocabModalBtn').addEventListener('click', () => addVocabModal.classList.add('hidden'));
    document.getElementById('cancelAddVocabBtn').addEventListener('click', () => addVocabModal.classList.add('hidden'));

    document.getElementById('addVocabForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const payload = {
        kana: document.getElementById('newVocabKana').value.trim(),
        kanji: document.getElementById('newVocabKanji').value.trim(),
        romaji: document.getElementById('newVocabRomaji').value.trim(),
        topic: document.getElementById('newVocabTopic').value.trim() || 'Sinh hoạt hằng ngày',
        meaning: document.getElementById('newVocabMeaning').value.trim(),
        example: document.getElementById('newVocabExample').value.trim()
      };
      try {
        const res = await apiFetch('/api/vocab', { method: 'POST', body: JSON.stringify(payload) });
        if (!res.pendingReview) {
          state.publicVocab.unshift(res.item);
          state.selectedIds.add(res.item.id);
        }
        applyUserBundle(res);
        handleNewBadgesNotification(res.newBadges);
        persistSelected();
        updateGlobalIndicators();
        e.target.reset();
        addVocabModal.classList.add('hidden');
        state.vocabPage = 1;
        renderVocabTab();
        if (res.pendingReview) {
          showToast(`Từ "${res.item.kanji || res.item.kana}" đã gửi vào hàng đợi duyệt của quản trị viên (+15 XP).`, {
            eyebrow: 'CHỜ KIỂM DUYỆT'
          });
        } else {
          showToast(`Từ "${res.item.kanji || res.item.kana}" đã hiển thị trong kho từ công khai (+15 XP).`, {
            eyebrow: 'ĐÃ LƯU ĐÓNG GÓP'
          });
        }
      } catch (err) {
        document.getElementById('addVocabErrorText').textContent = err.message;
        document.getElementById('addVocabErrorBox').classList.remove('hidden');
      }
    });

    document.getElementById('closeDetailModalBtn').addEventListener('click', () =>
      document.getElementById('detailModal').classList.add('hidden')
    );

    ['authModal', 'quickDictModal', 'detailModal', 'addVocabModal'].forEach((mid) => {
      document.getElementById(mid).addEventListener('click', (e) => {
        if (e.target.id === mid) document.getElementById(mid).classList.add('hidden');
      });
    });

    // Keyboard Shortcuts
    document.addEventListener('keydown', (e) => {
      const tag = (e.target && e.target.tagName) || '';
      const isTyping = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';

      if (e.key === 'Escape') {
        ['quickDictModal', 'authModal', 'detailModal', 'addVocabModal'].forEach((id) =>
          document.getElementById(id).classList.add('hidden')
        );
        return;
      }

      if (state.activeTab === 'flashcard' && state.srsSubView === 'deck' && !isTyping) {
        if (e.code === 'Space') {
          e.preventDefault();
          toggleFlipFlashcard();
        } else if (['1', '2', '3', '4'].includes(e.key)) {
          gradeCurrentSrsCard(parseInt(e.key, 10) - 1);
        } else if (e.key.toLowerCase() === 's') {
          const c = getCurrentFlashcard();
          if (c) speakJapanese(c.type === 'kana' ? c.char : c.kana);
        }
      } else if (state.activeTab === 'exercises' && state.quizActive) {
        const q = state.quizQuestions[state.quizIndex];
        if (!state.quizAnswered && q && q.type === 'mc' && !isTyping && ['1', '2', '3', '4'].includes(e.key)) {
          selectMcChoice(parseInt(e.key, 10) - 1);
        } else if (state.quizAnswered && e.key === 'Enter') {
          e.preventDefault();
          nextQuizQuestion();
        }
      }
    });

    setInterval(checkDailyReminderAndDueSrs, 30000);
  }

  function init() {
    bindEvents();
    bootstrapApp();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
