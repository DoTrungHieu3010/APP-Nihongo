/* ==========================================================================
   NihonGo Admin Console Client Logic
   Zero Icons, Pure Editorial Typography UI
   ========================================================================== */

(() => {
  const THEME_KEY = 'nihongo_theme';

  const state = {
    section: 'overview',
    vocabStatus: 'pending',
    vocabQuery: '',
    vocabPage: 1,
    vocabPageSize: 10,
    vocabTotal: 0,
    vocabSelected: new Set(),
    editVocabStatus: 'approved',

    lessonLevel: 1,
    lessonsCache: [],

    userRole: 'all',
    userQuery: '',
    userPage: 1,
    userPageSize: 10,
    userTotal: 0,

    reportTab: 'open',
    reportsData: { openReports: [], resolvedReports: [] },

    confirmHandler: null,
    toastTimer: null
  };

  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatNum(n) {
    return Number(n || 0).toLocaleString('vi-VN');
  }

  function formatTimeHHMM(iso) {
    if (!iso) return '--:--';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso.slice(11, 16) || '--:--';
    return d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', hour12: false });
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
      const err = new Error(data.error || `Lỗi máy chủ (${res.status})`);
      err.status = res.status;
      throw err;
    }
    return data;
  }

  function showToast(message, eyebrow = 'HOÀN TẤT', isError = false) {
    const el = document.getElementById('adminToast');
    const eb = document.getElementById('adminToastEyebrow');
    const txt = document.getElementById('adminToastText');
    eb.textContent = eyebrow;
    eb.style.color = isError ? 'var(--danger)' : 'var(--success)';
    txt.textContent = message;
    el.classList.toggle('is-error', isError);
    el.classList.remove('hidden');
    if (state.toastTimer) clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => el.classList.add('hidden'), 3600);
  }

  function applyTheme(theme) {
    const t = theme === 'dark' ? 'dark' : 'light';
    document.documentElement.setAttribute('data-theme', t);
    localStorage.setItem(THEME_KEY, t);
    const btn = document.getElementById('adminThemeBtn');
    if (btn) btn.textContent = t === 'dark' ? 'Sáng' : 'Tối';
  }

  function openConfirm({ eyebrow, title, body, okLabel, onConfirm }) {
    document.getElementById('confirmEyebrow').textContent = eyebrow || 'XÁC NHẬN THAO TÁC';
    document.getElementById('confirmTitle').textContent = title || 'Xác nhận';
    document.getElementById('confirmBody').textContent = body || '';
    document.getElementById('confirmOkBtn').textContent = okLabel || 'Xác nhận';
    state.confirmHandler = onConfirm;
    document.getElementById('confirmModal').classList.remove('hidden');
  }

  function closeConfirm() {
    document.getElementById('confirmModal').classList.add('hidden');
    state.confirmHandler = null;
  }

  function switchSection(sec) {
    state.section = sec;
    document.querySelectorAll('.sidebar-btn').forEach((b) => {
      b.classList.toggle('active', b.dataset.section === sec);
    });
    document.querySelectorAll('.mobile-tab-btn').forEach((b) => {
      b.classList.toggle('active', b.dataset.section === sec);
    });
    document.querySelectorAll('.admin-panel').forEach((p) => {
      p.classList.toggle('active', p.id === `panel-${sec}`);
    });

    if (sec === 'overview') loadOverview();
    else if (sec === 'vocab') loadVocab();
    else if (sec === 'lessons') loadLessons();
    else if (sec === 'users') loadUsers();
    else if (sec === 'reports') loadReports();
    else if (sec === 'system') loadSystem();
  }

  // ==================== 01: OVERVIEW ====================
  async function loadOverview() {
    try {
      const data = await apiFetch('/api/admin/overview');
      const badge = document.getElementById('topbarDbBadge');
      badge.textContent = `${data.dbEngine} · Trực tuyến`;
      badge.className = 'pill pill-success';

      const k = data.kpis;
      document.getElementById('kpiTotalUsers').textContent = formatNum(k.totalUsers);
      document.getElementById('kpiNewUsers').textContent = `${formatNum(k.newUsers7d)} thành viên mới tuần này`;
      document.getElementById('kpiApprovedVocab').textContent = formatNum(k.approvedVocab);
      document.getElementById('kpiApproved7d').textContent = `${formatNum(k.approved7d)} từ duyệt tuần này`;
      document.getElementById('kpiPendingVocab').textContent = formatNum(k.pendingVocab);
      document.getElementById('kpiPendingToday').textContent = `${formatNum(k.pendingToday)} mục gửi hôm nay`;
      document.getElementById('kpiTodaySessions').textContent = formatNum(k.todaySessions);
      document.getElementById('kpiTodayTime').textContent = `Tính đến ${new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', hour12: false })}`;

      const pendBadge = document.getElementById('sidebarPendingBadge');
      pendBadge.textContent = formatNum(k.pendingVocab);
      pendBadge.classList.toggle('hidden', k.pendingVocab === 0);

      const repBadge = document.getElementById('sidebarReportBadge');
      repBadge.textContent = formatNum(k.openReports);
      repBadge.classList.toggle('hidden', k.openReports === 0);

      document.getElementById('overviewPriorityText').textContent =
        k.pendingVocab > 0
          ? `${formatNum(k.pendingVocab)} từ đang chờ duyệt và ${formatNum(k.openReports)} báo cáo chưa xử lý.`
          : 'Không có từ vựng nào đang chờ duyệt hôm nay.';

      // 7-day chart
      const chart = document.getElementById('overviewChart7d');
      chart.innerHTML = '';
      const maxVal = Math.max(1, ...data.chart7d.map((d) => d.count));
      if (data.chart7d.length >= 2) {
        document.getElementById('overviewDateRange').textContent =
          `${data.chart7d[0].label} - ${data.chart7d[data.chart7d.length - 1].label}`;
      }
      data.chart7d.forEach((d) => {
        const pct = Math.max(8, Math.round((d.count / maxVal) * 100));
        const col = document.createElement('div');
        col.className = 'chart-col';
        col.innerHTML = `
          <span class="chart-num ${d.isToday ? 'is-today' : ''}">${formatNum(d.count)}</span>
          <div class="chart-track">
            <div class="chart-fill ${d.isToday ? 'is-today' : ''}" style="height:${pct}%"></div>
          </div>
          <span class="chart-day">${escapeHtml(d.label)}</span>
        `;
        chart.appendChild(col);
      });

      // Recent logs
      const logsEl = document.getElementById('overviewRecentLogs');
      logsEl.innerHTML = '';
      if (!data.recentLogs.length) {
        logsEl.innerHTML = '<p class="page-desc">Chưa có nhật ký hoạt động nào.</p>';
      } else {
        data.recentLogs.slice(0, 5).forEach((l) => {
          const pillCls =
            l.statusLabel === 'Hoàn tất' ? 'pill-success'
            : l.statusLabel === 'Mới' ? 'pill-warning'
            : l.statusLabel === 'Đã gỡ' ? 'pill-danger'
            : 'pill-secondary';
          const row = document.createElement('div');
          row.className = 'log-row';
          row.innerHTML = `
            <div class="log-left">
              <span class="log-time">${escapeHtml(formatTimeHHMM(l.createdAt))}</span>
              <div>
                <div class="log-title">${escapeHtml(l.actionText)}</div>
                <div class="log-sub">${escapeHtml(l.actorName)} · ${escapeHtml(l.category)}</div>
              </div>
            </div>
            <span class="pill ${pillCls}">${escapeHtml(l.statusLabel)}</span>
          `;
          logsEl.appendChild(row);
        });
      }
    } catch (err) {
      if (err.status === 401 || err.status === 403) showLoginGate(err.message);
      else showToast(err.message, 'LỖI', true);
    }
  }

  // ==================== 02: VOCAB MODERATION ====================
  function updateVocabBulkBar() {
    const bar = document.getElementById('vocabBulkBar');
    const count = state.vocabSelected.size;
    bar.classList.toggle('hidden', count === 0);
    document.getElementById('vocabBulkCountText').textContent = `Đã chọn ${count} từ`;
  }

  async function loadVocab() {
    try {
      const qs = new URLSearchParams({
        status: state.vocabStatus,
        q: state.vocabQuery,
        page: String(state.vocabPage),
        pageSize: String(state.vocabPageSize)
      });
      const data = await apiFetch(`/api/admin/vocab?${qs.toString()}`);
      state.vocabTotal = data.total;

      // Update tab counts
      document.querySelectorAll('#vocabStatusTabs .seg-btn').forEach((btn) => {
        const st = btn.dataset.vstatus;
        const base = st === 'pending' ? 'Chờ duyệt' : st === 'approved' ? 'Đã duyệt' : 'Bị ẩn';
        btn.textContent = `${base} (${formatNum(data.counts[st] || 0)})`;
      });

      const tbody = document.getElementById('adminVocabTableBody');
      tbody.innerHTML = '';
      if (!data.items.length) {
        tbody.innerHTML = '<tr><td colspan="8" style="text-align:center; color:var(--muted); padding:24px;">Không có từ vựng nào trong mục này.</td></tr>';
      } else {
        data.items.forEach((item) => {
          const isSel = state.vocabSelected.has(item.id);
          const tr = document.createElement('tr');
          if (isSel) tr.classList.add('is-checked');

          const statusPill =
            item.status === 'pending' ? '<span class="pill pill-warning">Chờ duyệt</span>'
            : item.status === 'hidden' ? '<span class="pill pill-danger">Bị ẩn</span>'
            : '<span class="pill pill-success">Đã duyệt</span>';

          tr.innerHTML = `
            <td><button type="button" class="btn ${isSel ? 'btn-danger-outline' : 'btn-outline'} btn-sm v-pick">${isSel ? 'Đã chọn' : 'Chọn'}</button></td>
            <td class="jp-cell">${escapeHtml(item.kana)}</td>
            <td class="jp-cell">${escapeHtml(item.kanji || '—')}</td>
            <td>${escapeHtml(item.romaji)}</td>
            <td>${escapeHtml(item.topic)}</td>
            <td><strong>${escapeHtml(item.authorName)}</strong></td>
            <td>${statusPill}</td>
            <td>
              <div class="row-actions">
                ${item.status !== 'approved' ? '<button type="button" class="btn btn-primary btn-sm v-approve">Duyệt</button>' : ''}
                <button type="button" class="btn btn-outline btn-sm v-edit">Sửa</button>
                <button type="button" class="btn btn-ghost btn-sm v-delete">Xoá</button>
              </div>
            </td>
          `;

          tr.querySelector('.v-pick').addEventListener('click', () => {
            if (state.vocabSelected.has(item.id)) state.vocabSelected.delete(item.id);
            else state.vocabSelected.add(item.id);
            updateVocabBulkBar();
            loadVocab();
          });

          const appBtn = tr.querySelector('.v-approve');
          if (appBtn) {
            appBtn.addEventListener('click', async () => {
              try {
                await apiFetch(`/api/admin/vocab/${encodeURIComponent(item.id)}`, {
                  method: 'PUT',
                  body: JSON.stringify({ status: 'approved' })
                });
                state.vocabSelected.delete(item.id);
                updateVocabBulkBar();
                showToast(`Đã duyệt từ "${item.kana}" vào kho công khai.`, 'ĐÃ DUYỆT TỪ');
                loadVocab();
              } catch (err) {
                showToast(err.message, 'LỖI', true);
              }
            });
          }

          tr.querySelector('.v-edit').addEventListener('click', () => openEditVocabModal(item));
          tr.querySelector('.v-delete').addEventListener('click', () => {
            openConfirm({
              eyebrow: 'XOÁ TỪ VỰNG',
              title: `Xoá từ "${item.kana}"?`,
              body: 'Thao tác này sẽ xoá vĩnh viễn từ vựng khỏi cơ sở dữ liệu và không thể hoàn tác.',
              okLabel: 'Xoá vĩnh viễn',
              onConfirm: async () => {
                await apiFetch(`/api/admin/vocab/${encodeURIComponent(item.id)}`, { method: 'DELETE' });
                state.vocabSelected.delete(item.id);
                updateVocabBulkBar();
                showToast(`Đã xoá từ "${item.kana}".`, 'ĐÃ XOÁ TỪ');
                loadVocab();
              }
            });
          });

          tbody.appendChild(tr);
        });
      }

      const totalPages = Math.max(1, Math.ceil(data.total / state.vocabPageSize));
      document.getElementById('adminVocabFooterText').textContent =
        `Hiển thị ${data.items.length} / ${formatNum(data.total)} từ · Trang ${state.vocabPage}/${totalPages}`;
      document.getElementById('adminVocabPrevBtn').disabled = state.vocabPage <= 1;
      document.getElementById('adminVocabNextBtn').disabled = state.vocabPage >= totalPages;
    } catch (err) {
      showToast(err.message, 'LỖI', true);
    }
  }

  function openEditVocabModal(item) {
    document.getElementById('editVocabId').value = item.id;
    document.getElementById('editVocabSub').textContent = `Người gửi: ${item.authorName}. Các trường có dấu * là bắt buộc.`;
    document.getElementById('editVocabKana').value = item.kana || '';
    document.getElementById('editVocabKanji').value = item.kanji || '';
    document.getElementById('editVocabRomaji').value = item.romaji || '';
    document.getElementById('editVocabTopic').value = item.topic || '';
    document.getElementById('editVocabMeaning').value = item.meaning || '';
    document.getElementById('editVocabExample').value = item.example || '';
    setEditVocabStatus(item.status || 'approved');
    document.getElementById('editVocabModal').classList.remove('hidden');
  }

  function setEditVocabStatus(st) {
    state.editVocabStatus = st;
    document.querySelectorAll('#editVocabStatusGroup .seg-btn').forEach((b) => {
      b.classList.toggle('active', b.dataset.status === st);
    });
  }

  async function saveEditVocab(forceApproved) {
    const id = document.getElementById('editVocabId').value;
    const payload = {
      kana: document.getElementById('editVocabKana').value.trim(),
      kanji: document.getElementById('editVocabKanji').value.trim(),
      romaji: document.getElementById('editVocabRomaji').value.trim(),
      topic: document.getElementById('editVocabTopic').value.trim(),
      meaning: document.getElementById('editVocabMeaning').value.trim(),
      example: document.getElementById('editVocabExample').value.trim(),
      status: forceApproved ? 'approved' : state.editVocabStatus
    };
    try {
      await apiFetch(`/api/admin/vocab/${encodeURIComponent(id)}`, {
        method: 'PUT',
        body: JSON.stringify(payload)
      });
      document.getElementById('editVocabModal').classList.add('hidden');
      showToast(
        forceApproved ? `Đã lưu và duyệt từ "${payload.kana}".` : `Đã lưu thay đổi cho từ "${payload.kana}".`,
        forceApproved ? 'ĐÃ DUYỆT TỪ' : 'ĐÃ CẬP NHẬT'
      );
      loadVocab();
    } catch (err) {
      showToast(err.message, 'LỖI', true);
    }
  }

  // ==================== 03: LESSONS & SRS ====================
  async function loadLessons() {
    try {
      const data = await apiFetch('/api/admin/lessons');
      state.lessonsCache = data.lessons || [];
      renderLessonsGrid();

      document.getElementById('adminSeedSummary').textContent =
        `${data.deckCount} bộ thẻ · ${formatNum(data.kanaCount)} mục Kana. Chạy kiểm tra để đối chiếu bộ mẫu mà không ghi đè dữ liệu.`;
      const seedBadge = document.getElementById('adminSeedBadge');
      seedBadge.textContent = data.seedValid ? 'Seed hợp lệ' : 'Cần kiểm tra Seed';
      seedBadge.className = `pill ${data.seedValid ? 'pill-success' : 'pill-warning'}`;

      const decksEl = document.getElementById('adminDecksList');
      decksEl.innerHTML = '';
      (data.decks || []).forEach((dk) => {
        const row = document.createElement('div');
        row.className = 'log-row';
        row.innerHTML = `
          <div>
            <div class="log-title">${escapeHtml(dk.name)}</div>
            <div class="log-sub">${formatNum(dk.count)} thẻ</div>
          </div>
          <span class="pill pill-success">${escapeHtml(dk.status)}</span>
        `;
        decksEl.appendChild(row);
      });
    } catch (err) {
      showToast(err.message, 'LỖI', true);
    }
  }

  function renderLessonsGrid() {
    const grid = document.getElementById('adminLessonsGrid');
    grid.innerHTML = '';
    const filtered = state.lessonsCache.filter((l) => Number(l.level) === Number(state.lessonLevel));
    if (!filtered.length) {
      grid.innerHTML = '<div class="surface-card" style="grid-column:1/-1;"><p class="page-desc">Chưa có bài học nào ở cấp độ này. Bấm "Thêm bài học" để tạo mới.</p></div>';
      return;
    }
    filtered.forEach((lsn, idx) => {
      const card = document.createElement('div');
      card.className = 'lesson-card';
      card.innerHTML = `
        <div class="card-head">
          <span class="eyebrow">BÀI ${String(lsn.orderNo || idx + 1).padStart(2, '0')}</span>
          <span class="pill pill-secondary">+${lsn.xpReward} XP</span>
        </div>
        <strong style="font-size:17px;">${escapeHtml(lsn.title)}</strong>
        ${lsn.sampleJp ? `<p class="lesson-jp">${escapeHtml(lsn.sampleJp)}</p>` : ''}
        <p class="page-desc" style="margin:0;">${escapeHtml(lsn.grammarNote || lsn.subtitle || '')}</p>
        <div style="margin-top:auto; padding-top:8px; border-top:1px solid var(--border);">
          <button type="button" class="btn btn-outline btn-sm lsn-edit">Sửa bài</button>
        </div>
      `;
      card.querySelector('.lsn-edit').addEventListener('click', () => openLessonModal(lsn));
      grid.appendChild(card);
    });
  }

  function openLessonModal(lsn = null) {
    document.getElementById('lessonModalTitle').textContent = lsn ? 'Chỉnh sửa bài học' : 'Thêm bài học mới';
    document.getElementById('lessonIdInput').value = lsn ? lsn.id : '';
    document.getElementById('lessonLevelInput').value = String(lsn ? lsn.level : state.lessonLevel);
    document.getElementById('lessonXpInput').value = String(lsn ? lsn.xpReward : 25);
    document.getElementById('lessonTitleInput').value = lsn ? lsn.title : '';
    document.getElementById('lessonSampleJpInput').value = lsn ? lsn.sampleJp : '';
    document.getElementById('lessonGrammarInput').value = lsn ? lsn.grammarNote : '';
    document.getElementById('lessonModal').classList.remove('hidden');
  }

  // ==================== 04: USERS ====================
  async function loadUsers() {
    try {
      const qs = new URLSearchParams({
        role: state.userRole,
        q: state.userQuery,
        page: String(state.userPage),
        pageSize: String(state.userPageSize)
      });
      const data = await apiFetch(`/api/admin/users?${qs.toString()}`);
      state.userTotal = data.total;

      const tbody = document.getElementById('adminUsersTableBody');
      tbody.innerHTML = '';
      if (!data.users.length) {
        tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; color:var(--muted); padding:24px;">Không tìm thấy người dùng phù hợp.</td></tr>';
      } else {
        data.users.forEach((u) => {
          const isAdmin = u.role === 'admin';
          const tr = document.createElement('tr');
          tr.innerHTML = `
            <td>
              <div style="font-weight:700;">${escapeHtml(u.displayName)}</div>
              <div class="log-sub">@${escapeHtml(u.username)}${u.email ? ` · ${escapeHtml(u.email)}` : ''}</div>
            </td>
            <td><span class="pill ${isAdmin ? 'pill-secondary' : 'pill-muted'}">${isAdmin ? 'Admin' : 'Thành viên'}</span></td>
            <td><strong>${u.currentStreak}</strong> ngày</td>
            <td><strong>${formatNum(u.xp)}</strong></td>
            <td><span class="pill ${u.isLocked ? 'pill-danger' : 'pill-success'}">${u.isLocked ? 'Đã khoá' : 'Hoạt động'}</span></td>
            <td>
              <div class="row-actions">
                <button type="button" class="btn btn-outline btn-sm u-role">Đổi vai trò</button>
                <button type="button" class="btn btn-ghost btn-sm u-lock">${u.isLocked ? 'Mở khoá' : 'Khoá'}</button>
              </div>
            </td>
          `;

          tr.querySelector('.u-role').addEventListener('click', async () => {
            const nextRole = isAdmin ? 'member' : 'admin';
            try {
              await apiFetch(`/api/admin/users/${u.id}/role`, {
                method: 'PUT',
                body: JSON.stringify({ role: nextRole })
              });
              showToast(`Đã đổi vai trò của ${u.displayName} thành ${nextRole === 'admin' ? 'Admin' : 'Thành viên'}.`, 'CẬP NHẬT VAI TRÒ');
              loadUsers();
            } catch (err) {
              showToast(err.message, 'LỖI', true);
            }
          });

          tr.querySelector('.u-lock').addEventListener('click', () => {
            const nextLock = !u.isLocked;
            openConfirm({
              eyebrow: nextLock ? 'KHOÁ TÀI KHOẢN' : 'MỞ KHOÁ TÀI KHOẢN',
              title: `${nextLock ? 'Khoá' : 'Mở khoá'} tài khoản ${u.displayName}?`,
              body: nextLock
                ? 'Người dùng này sẽ không thể đăng nhập cho đến khi quản trị viên mở khoá lại.'
                : 'Người dùng này sẽ có thể đăng nhập và học lại bình thường.',
              okLabel: nextLock ? 'Khoá tài khoản' : 'Mở khoá',
              onConfirm: async () => {
                await apiFetch(`/api/admin/users/${u.id}/lock`, {
                  method: 'PUT',
                  body: JSON.stringify({ isLocked: nextLock })
                });
                showToast(`Đã ${nextLock ? 'khoá' : 'mở khoá'} tài khoản ${u.displayName}.`, 'CẬP NHẬT TÀI KHOẢN');
                loadUsers();
              }
            });
          });

          tbody.appendChild(tr);
        });
      }

      const totalPages = Math.max(1, Math.ceil(data.total / state.userPageSize));
      document.getElementById('adminUsersFooterText').textContent =
        `Hiển thị ${data.users.length} / ${formatNum(data.total)} tài khoản · Trang ${state.userPage}/${totalPages}`;
      document.getElementById('adminUsersPrevBtn').disabled = state.userPage <= 1;
      document.getElementById('adminUsersNextBtn').disabled = state.userPage >= totalPages;
    } catch (err) {
      showToast(err.message, 'LỖI', true);
    }
  }

  // ==================== 05: REPORTS ====================
  async function loadReports() {
    try {
      const data = await apiFetch('/api/admin/reports');
      state.reportsData = data;
      document.getElementById('openReportsCountPill').textContent = `${data.openReports.length} báo cáo mới`;
      renderReportsView();
    } catch (err) {
      showToast(err.message, 'LỖI', true);
    }
  }

  function renderReportsView() {
    const grid = document.getElementById('adminReportsGrid');
    grid.innerHTML = '';
    const list = state.reportTab === 'open' ? state.reportsData.openReports : state.reportsData.resolvedReports;

    if (!list.length) {
      grid.innerHTML = '<div class="surface-card" style="grid-column:1/-1;"><p class="page-desc">Không có báo cáo nào trong mục này.</p></div>';
    } else {
      list.forEach((rep) => {
        const card = document.createElement('div');
        card.className = 'report-card';
        card.innerHTML = `
          <div class="card-head">
            <span class="eyebrow-muted">${escapeHtml(rep.code)}</span>
            <span class="pill pill-warning">${escapeHtml(rep.reason)}</span>
          </div>
          <strong style="font-size:16px;">${escapeHtml(rep.targetTitle)}</strong>
          <p class="page-desc" style="margin:0;">${escapeHtml(rep.detail)}</p>
          <div class="excerpt-box">
            <span class="eyebrow-muted" style="display:block; margin-bottom:4px;">NỘI DUNG ĐƯỢC BÁO CÁO</span>
            ${escapeHtml(rep.excerpt || rep.targetTitle)}
          </div>
          <span class="log-sub">${escapeHtml(rep.reporterName)} · ${escapeHtml(formatTimeHHMM(rep.createdAt))}</span>
          ${
            rep.status === 'open'
              ? `<div class="toolbar-row" style="padding-top:8px; border-top:1px solid var(--border); margin-top:auto;">
                  <button type="button" class="btn btn-outline btn-sm r-keep">Giữ lại</button>
                  <button type="button" class="btn btn-ghost btn-sm r-remove">Gỡ nội dung</button>
                </div>`
              : `<div style="padding-top:8px; border-top:1px solid var(--border); margin-top:auto;">
                  <span class="pill ${rep.status === 'kept' ? 'pill-success' : 'pill-danger'}">${rep.status === 'kept' ? 'Đã giữ lại' : 'Đã gỡ'}</span>
                </div>`
          }
        `;

        if (rep.status === 'open') {
          card.querySelector('.r-keep').addEventListener('click', async () => {
            await apiFetch(`/api/admin/reports/${rep.id}/resolve`, {
              method: 'POST',
              body: JSON.stringify({ decision: 'kept' })
            });
            showToast(`Đã giữ lại nội dung cho báo cáo ${rep.code}.`, 'ĐÃ XỬ LÝ');
            loadReports();
          });
          card.querySelector('.r-remove').addEventListener('click', () => {
            openConfirm({
              eyebrow: 'GỠ NỘI DUNG VI PHẠM',
              title: `Gỡ nội dung của ${rep.code}?`,
              body: 'Nếu đây là từ vựng công khai, từ sẽ bị ẩn khỏi kho công khai và ghi nhận vào nhật ký.',
              okLabel: 'Gỡ nội dung',
              onConfirm: async () => {
                await apiFetch(`/api/admin/reports/${rep.id}/resolve`, {
                  method: 'POST',
                  body: JSON.stringify({ decision: 'removed' })
                });
                showToast(`Đã gỡ nội dung liên quan tới ${rep.code}.`, 'ĐÃ GỠ NỘI DUNG');
                loadReports();
              }
            });
          });
        }
        grid.appendChild(card);
      });
    }

    const resList = document.getElementById('resolvedReportsList');
    resList.innerHTML = '';
    if (!state.reportsData.resolvedReports.length) {
      resList.innerHTML = '<p class="page-desc">Chưa có báo cáo nào được xử lý gần đây.</p>';
    } else {
      state.reportsData.resolvedReports.slice(0, 6).forEach((r) => {
        const row = document.createElement('div');
        row.className = 'log-row';
        row.innerHTML = `
          <div class="log-left">
            <span class="log-time">${escapeHtml(formatTimeHHMM(r.resolvedAt || r.createdAt))}</span>
            <span class="log-title">${escapeHtml(r.code)} · ${escapeHtml(r.targetTitle)}</span>
          </div>
          <span class="pill ${r.status === 'kept' ? 'pill-success' : 'pill-danger'}">${r.status === 'kept' ? 'Giữ lại' : 'Đã gỡ'}</span>
        `;
        resList.appendChild(row);
      });
    }
  }

  // ==================== 06: SYSTEM ====================
  async function loadSystem() {
    try {
      const data = await apiFetch('/api/admin/system');
      document.getElementById('sysDbTitle').textContent = `Cơ sở dữ liệu ${data.engine}`;
      document.getElementById('sysDbTarget').textContent = `${data.targetLabel} (${formatNum(data.counts.vocab)} từ · ${formatNum(data.counts.users)} tài khoản)`;
      document.getElementById('sysLastSync').textContent = data.lastSync;

      const list = document.getElementById('sysLogsList');
      list.innerHTML = '';
      (data.logs || []).forEach((l) => {
        const row = document.createElement('div');
        row.className = 'log-row';
        row.innerHTML = `
          <div class="log-left">
            <span class="log-time">${escapeHtml(formatTimeHHMM(l.createdAt))}</span>
            <span class="log-title">${escapeHtml(l.actionText)}</span>
          </div>
          <span style="font-weight:700; color:${l.httpCode >= 400 ? 'var(--danger)' : 'var(--success)'};">${l.httpCode}</span>
        `;
        list.appendChild(row);
      });
    } catch (err) {
      showToast(err.message, 'LỖI', true);
    }
  }

  // ==================== AUTH GATE & INIT ====================
  function showLoginGate(msg = '') {
    document.getElementById('adminWorkspace').classList.add('hidden');
    document.getElementById('adminMobileNav').classList.add('hidden');
    document.getElementById('adminLogoutBtn').classList.add('hidden');
    document.getElementById('adminLoginGate').classList.remove('hidden');
    const errBox = document.getElementById('adminLoginError');
    if (msg) {
      errBox.textContent = msg;
      errBox.classList.remove('hidden');
    } else {
      errBox.classList.add('hidden');
    }
  }

  function showWorkspace() {
    document.getElementById('adminLoginGate').classList.add('hidden');
    document.getElementById('adminWorkspace').classList.remove('hidden');
    document.getElementById('adminMobileNav').classList.remove('hidden');
    document.getElementById('adminLogoutBtn').classList.remove('hidden');
    switchSection('overview');
  }

  async function bootstrapAdmin() {
    applyTheme(localStorage.getItem(THEME_KEY) || 'light');
    try {
      await apiFetch('/api/admin/overview');
      showWorkspace();
    } catch (err) {
      showLoginGate(err.status === 403 ? 'Tài khoản hiện tại không có quyền Quản trị viên. Vui lòng đăng nhập bằng tài khoản Admin.' : '');
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('adminThemeBtn').addEventListener('click', () => {
      const cur = document.documentElement.getAttribute('data-theme');
      applyTheme(cur === 'dark' ? 'light' : 'dark');
    });

    document.getElementById('collapseSidebarBtn').addEventListener('click', () => {
      const sb = document.getElementById('adminSidebar');
      const collapsed = sb.classList.toggle('is-collapsed');
      document.getElementById('collapseSidebarBtn').textContent = collapsed ? 'Mở rộng' : 'Thu gọn';
    });

    document.querySelectorAll('.sidebar-btn, .mobile-tab-btn').forEach((btn) => {
      btn.addEventListener('click', () => switchSection(btn.dataset.section));
    });

    document.getElementById('openPendingQueueBtn').addEventListener('click', () => {
      state.vocabStatus = 'pending';
      state.vocabPage = 1;
      document.querySelectorAll('#vocabStatusTabs .seg-btn').forEach((b) => {
        b.classList.toggle('active', b.dataset.vstatus === 'pending');
      });
      switchSection('vocab');
    });

    // Global topbar search jumps to vocab or users depending on current tab
    document.getElementById('globalAdminSearch').addEventListener('keydown', (e) => {
      if (e.key !== 'Enter') return;
      const q = e.target.value.trim();
      if (state.section === 'users') {
        state.userQuery = q;
        state.userPage = 1;
        document.getElementById('adminUserSearch').value = q;
        loadUsers();
      } else {
        state.vocabQuery = q;
        state.vocabPage = 1;
        document.getElementById('vocabModSearch').value = q;
        switchSection('vocab');
      }
    });

    // Login & Logout
    document.getElementById('adminLoginForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const username = document.getElementById('adminLoginUser').value.trim();
      const password = document.getElementById('adminLoginPass').value;
      try {
        const res = await apiFetch('/api/auth/login', {
          method: 'POST',
          body: JSON.stringify({ username, password })
        });
        if (!res.user || res.user.role !== 'admin') {
          showLoginGate('Tài khoản này không có quyền Quản trị viên.');
          return;
        }
        showWorkspace();
      } catch (err) {
        showLoginGate(err.message);
      }
    });

    document.getElementById('adminLogoutBtn').addEventListener('click', async () => {
      await apiFetch('/api/auth/logout', { method: 'POST' }).catch(() => {});
      showLoginGate('');
    });

    // Vocab moderation controls
    document.querySelectorAll('#vocabStatusTabs .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.vocabStatus = btn.dataset.vstatus;
        state.vocabPage = 1;
        state.vocabSelected.clear();
        updateVocabBulkBar();
        document.querySelectorAll('#vocabStatusTabs .seg-btn').forEach((b) => b.classList.toggle('active', b === btn));
        loadVocab();
      });
    });

    let vocabTimer = null;
    document.getElementById('vocabModSearch').addEventListener('input', (e) => {
      state.vocabQuery = e.target.value.trim();
      state.vocabPage = 1;
      clearTimeout(vocabTimer);
      vocabTimer = setTimeout(loadVocab, 200);
    });

    document.getElementById('adminVocabPrevBtn').addEventListener('click', () => {
      if (state.vocabPage > 1) {
        state.vocabPage -= 1;
        loadVocab();
      }
    });
    document.getElementById('adminVocabNextBtn').addEventListener('click', () => {
      const totalPages = Math.max(1, Math.ceil(state.vocabTotal / state.vocabPageSize));
      if (state.vocabPage < totalPages) {
        state.vocabPage += 1;
        loadVocab();
      }
    });

    document.getElementById('vocabBulkClearBtn').addEventListener('click', () => {
      state.vocabSelected.clear();
      updateVocabBulkBar();
      loadVocab();
    });

    document.getElementById('vocabBulkApproveBtn').addEventListener('click', async () => {
      const ids = [...state.vocabSelected];
      if (!ids.length) return;
      try {
        await apiFetch('/api/admin/vocab/bulk-approve', {
          method: 'POST',
          body: JSON.stringify({ ids })
        });
        state.vocabSelected.clear();
        updateVocabBulkBar();
        showToast(`Đã duyệt hàng loạt ${ids.length} từ vựng.`, 'ĐÃ DUYỆT TỪ');
        loadVocab();
      } catch (err) {
        showToast(err.message, 'LỖI', true);
      }
    });

    // Edit vocab modal
    document.querySelectorAll('#editVocabStatusGroup .seg-btn').forEach((b) => {
      b.addEventListener('click', () => setEditVocabStatus(b.dataset.status));
    });
    document.getElementById('closeEditVocabBtn').addEventListener('click', () =>
      document.getElementById('editVocabModal').classList.add('hidden')
    );
    document.getElementById('saveVocabOnlyBtn').addEventListener('click', () => saveEditVocab(false));
    document.getElementById('editVocabForm').addEventListener('submit', (e) => {
      e.preventDefault();
      saveEditVocab(true);
    });

    // Lessons & Seed
    document.querySelectorAll('#lessonLevelTabs .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.lessonLevel = Number(btn.dataset.level);
        document.querySelectorAll('#lessonLevelTabs .seg-btn').forEach((b) => b.classList.toggle('active', b === btn));
        renderLessonsGrid();
      });
    });

    document.getElementById('openNewLessonBtn').addEventListener('click', () => openLessonModal(null));
    document.getElementById('closeLessonModalBtn').addEventListener('click', () =>
      document.getElementById('lessonModal').classList.add('hidden')
    );
    document.getElementById('cancelLessonModalBtn').addEventListener('click', () =>
      document.getElementById('lessonModal').classList.add('hidden')
    );
    document.getElementById('lessonForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const payload = {
        id: document.getElementById('lessonIdInput').value || undefined,
        level: Number(document.getElementById('lessonLevelInput').value),
        xpReward: Number(document.getElementById('lessonXpInput').value),
        title: document.getElementById('lessonTitleInput').value.trim(),
        sampleJp: document.getElementById('lessonSampleJpInput').value.trim(),
        grammarNote: document.getElementById('lessonGrammarInput').value.trim()
      };
      try {
        await apiFetch('/api/admin/lessons', { method: 'POST', body: JSON.stringify(payload) });
        document.getElementById('lessonModal').classList.add('hidden');
        showToast(`Đã lưu bài học "${payload.title}".`, 'LỘ TRÌNH');
        loadLessons();
      } catch (err) {
        showToast(err.message, 'LỖI', true);
      }
    });

    document.getElementById('checkSeedBtn').addEventListener('click', async () => {
      try {
        const res = await apiFetch('/api/admin/seed-check', { method: 'POST', body: JSON.stringify({ runSeed: false }) });
        showToast(`Đã kiểm tra Seed: ${res.kanaCount} Kana, ${formatNum(res.vocabCount)} từ vựng.`, 'KIỂM TRA SEED');
        loadLessons();
      } catch (err) {
        showToast(err.message, 'LỖI', true);
      }
    });

    // Users
    document.querySelectorAll('#userRoleTabs .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.userRole = btn.dataset.urole;
        state.userPage = 1;
        document.querySelectorAll('#userRoleTabs .seg-btn').forEach((b) => b.classList.toggle('active', b === btn));
        loadUsers();
      });
    });

    let userTimer = null;
    document.getElementById('adminUserSearch').addEventListener('input', (e) => {
      state.userQuery = e.target.value.trim();
      state.userPage = 1;
      clearTimeout(userTimer);
      userTimer = setTimeout(loadUsers, 200);
    });

    document.getElementById('adminUsersPrevBtn').addEventListener('click', () => {
      if (state.userPage > 1) {
        state.userPage -= 1;
        loadUsers();
      }
    });
    document.getElementById('adminUsersNextBtn').addEventListener('click', () => {
      const totalPages = Math.max(1, Math.ceil(state.userTotal / state.userPageSize));
      if (state.userPage < totalPages) {
        state.userPage += 1;
        loadUsers();
      }
    });

    // Reports
    document.querySelectorAll('#reportStatusTabs .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.reportTab = btn.dataset.rstatus;
        document.querySelectorAll('#reportStatusTabs .seg-btn').forEach((b) => b.classList.toggle('active', b === btn));
        renderReportsView();
      });
    });

    // System
    document.getElementById('sysRunSeedBtn').addEventListener('click', async () => {
      try {
        const res = await apiFetch('/api/admin/seed-check', { method: 'POST', body: JSON.stringify({ runSeed: true }) });
        showToast(`Chạy Seed mẫu hoàn tất (${res.kanaCount} Kana, ${formatNum(res.vocabCount)} từ).`, 'HỆ THỐNG');
        loadSystem();
      } catch (err) {
        showToast(err.message, 'LỖI', true);
      }
    });

    document.getElementById('sysClearSwBtn').addEventListener('click', async () => {
      if ('caches' in window) {
        const keys = await caches.keys();
        await Promise.all(keys.map((k) => caches.delete(k)));
      }
      showToast('Đã xoá cache Service Worker trên trình duyệt hiện tại.', 'CACHE');
    });

    // Confirm modal
    document.getElementById('confirmCancelBtn').addEventListener('click', closeConfirm);
    document.getElementById('confirmOkBtn').addEventListener('click', async () => {
      const fn = state.confirmHandler;
      closeConfirm();
      if (fn) {
        try {
          await fn();
        } catch (err) {
          showToast(err.message, 'LỖI', true);
        }
      }
    });

    bootstrapAdmin();
  });
})();
