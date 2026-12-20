/* Neural Nexus AI Institute — Admin Dashboard Logic */

window.NNAdmin = (function () {
  const CSRF = window.__CSRF_TOKEN__ || '';
  let categoriesCache = [];
  let manualsCache = [];
  let enquiriesCache = [];

  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function toast(msg, type = 'success') {
    const el = document.getElementById('globalToast');
    if (!el) return;
    el.innerHTML = `<div class="alert alert-${type}">${esc(msg)}</div>`;
    setTimeout(() => { if (el.firstElementChild) el.innerHTML = ''; }, 5000);
  }

  function boxAlert(id, msg, type = 'error') {
    const el = document.getElementById(id);
    if (el) el.innerHTML = `<div class="alert alert-${type}">${esc(msg)}</div>`;
  }

  function openModal(id) {
    const el = document.getElementById(id);
    if (el) el.classList.add('open');
  }

  function closeModal(id) {
    const el = document.getElementById(id);
    if (el) el.classList.remove('open');
  }

  async function apiFetch(url, options = {}) {
    const headers = Object.assign({}, options.headers || {});
    if (options.method && !['GET', 'HEAD'].includes(options.method.toUpperCase())) {
      headers['X-CSRF-Token'] = CSRF;
    }
    const res = await fetch(url, Object.assign({}, options, { headers }));
    if (res.status === 401) {
      window.location.href = '/admin/login';
      throw new Error('Session expired');
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || 'Request failed');
    return data;
  }

  const PANEL_TITLES = {
    dashboard: 'Dashboard Overview',
    manuals: 'Manage Manuals',
    'add-manual': 'Add New Manual',
    categories: 'Manage Categories',
    enquiries: 'Student Enquiries',
    downloads: 'Manual Download Records',
    analytics: 'Download & Lead Analytics',
    settings: 'Website Content Management',
    password: 'Change Admin Password',
  };

  function switchPanel(name) {
    document.querySelectorAll('.admin-panel').forEach((p) => p.classList.toggle('active', p.id === `panel-${name}`));
    document.querySelectorAll('.sidebar-nav .nav-item').forEach((b) => b.classList.toggle('active', b.dataset.panel === name));
    document.getElementById('topbarHeading').textContent = PANEL_TITLES[name] || 'Admin Dashboard';
    document.getElementById('adminSidebar').classList.remove('open');

    if (name === 'dashboard' || name === 'analytics') loadDashboard();
    if (name === 'manuals') loadManuals();
    if (name === 'categories') loadCategories();
    if (name === 'enquiries') loadEnquiries();
    if (name === 'downloads') loadDownloads();
    if (name === 'settings') loadSettings();
  }

  // Sidebar listeners
  document.querySelectorAll('.sidebar-nav .nav-item').forEach((btn) => {
    btn.addEventListener('click', () => switchPanel(btn.dataset.panel));
  });
  const toggleBtn = document.getElementById('sidebarToggle');
  if (toggleBtn) toggleBtn.addEventListener('click', () => document.getElementById('adminSidebar').classList.toggle('open'));

  // Logout
  document.getElementById('logoutBtn').addEventListener('click', async () => {
    try {
      const data = await apiFetch('/api/admin/logout', { method: 'POST' });
      window.location.href = data.redirect_url || '/admin/login';
    } catch {
      window.location.href = '/admin/login';
    }
  });

  // 1. Dashboard & Analytics
  async function loadDashboard() {
    const data = await apiFetch('/api/admin/dashboard');
    const k = data.kpis;
    document.getElementById('kpiManuals').textContent = k.total_manuals;
    document.getElementById('kpiPublishedSub').textContent = `${k.published_manuals} Published`;
    document.getElementById('kpiEnquiries').textContent = k.total_enquiries;
    document.getElementById('kpiDownloads').textContent = k.total_downloads;
    document.getElementById('kpiVisitors').textContent = k.total_visitors;
    document.getElementById('kpiCategories').textContent = k.total_categories;
    document.getElementById('kpiRecent').textContent = k.recent_downloads_count;

    NNCharts.renderLineChart('dashDailyChart', data.daily_downloads, 'day', 'downloads', 'Downloads will appear here once visitors register.', '#2563EB');
    NNCharts.renderBarChart('dashTopManualsChart', data.top_manuals, 'title', 'downloads', 'No manual downloads recorded yet.');
    NNCharts.renderLineChart('anaDailyChart', data.daily_downloads, 'day', 'downloads', 'No daily downloads yet.', '#2563EB');
    NNCharts.renderLineChart('anaMonthlyChart', data.monthly_downloads, 'month', 'downloads', 'No monthly downloads yet.', '#7C3AED');
    NNCharts.renderBarChart('anaCategoryChart', data.category_interest, 'category', 'downloads', 'No category interest data yet.');
    NNCharts.renderBarChart('anaCourseEnqChart', data.enquiries_by_course, 'course', 'count', 'No student enquiries yet.');

    const recentBody = document.getElementById('recentDownloadsBody');
    recentBody.innerHTML = data.recent_downloads.length
      ? data.recent_downloads
          .map(
            (r) => `
        <tr>
          <td><strong>${esc(r.download_record_id)}</strong></td>
          <td>${esc(r.visitor_name)}<br><small style="color:var(--muted);">${esc(r.email)}</small></td>
          <td>${esc(r.manual_title_snapshot)}</td>
          <td>${esc(r.category_name_snapshot)}</td>
          <td>${esc(r.created_at)}</td>
        </tr>`
          )
          .join('')
      : '<tr><td colspan="5" style="text-align:center;color:var(--muted);padding:24px;">No downloads recorded yet.</td></tr>';

    const logsBody = document.getElementById('activityLogsBody');
    if (logsBody) {
      logsBody.innerHTML = data.recent_logs
        .map(
          (l) => `
        <tr>
          <td><strong>${esc(l.admin_username)}</strong></td>
          <td><span class="badge badge-new">${esc(l.action)}</span></td>
          <td>${esc(l.entity_type)}</td>
          <td>${esc(l.details)}</td>
          <td>${esc(l.created_at)}</td>
        </tr>`
        )
        .join('');
    }
  }

  // Categories
  function populateCategorySelects() {
    const selects = [
      { id: 'newCategory', placeholder: 'Select category...' },
      { id: 'editCategory', placeholder: 'Select category...' },
      { id: 'admManualCatFilter', placeholder: 'All Categories' },
    ];
    selects.forEach(({ id, placeholder }) => {
      const el = document.getElementById(id);
      if (!el) return;
      const cur = el.value;
      el.innerHTML = `<option value="">${placeholder}</option>` +
        categoriesCache.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join('');
      if (cur) el.value = cur;
    });
  }

  async function loadCategories() {
    const data = await apiFetch('/api/admin/categories');
    categoriesCache = data.categories;
    populateCategorySelects();
    const body = document.getElementById('categoriesTableBody');
    if (!body) return;
    body.innerHTML = categoriesCache
      .map(
        (c) => `
      <tr>
        <td>${c.display_order}</td>
        <td><strong>${esc(c.name)}</strong></td>
        <td>${esc(c.description)}</td>
        <td>${c.manual_count}</td>
        <td class="table-actions">
          <button class="btn btn-secondary btn-sm" onclick="NNAdmin.deleteCategory(${c.id}, '${esc(c.name).replace(/&#39;/g, "\\'")}')">Delete</button>
        </td>
      </tr>`
      )
      .join('');
  }

  document.getElementById('addCatForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      await apiFetch('/api/admin/categories', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: document.getElementById('catName').value.trim(),
          description: document.getElementById('catDesc').value.trim(),
          display_order: categoriesCache.length + 1,
        }),
      });
      document.getElementById('addCatForm').reset();
      boxAlert('catAlert', 'Category added successfully.', 'success');
      loadCategories();
    } catch (err) {
      boxAlert('catAlert', err.message, 'error');
    }
  });

  async function deleteCategory(id, name) {
    if (!confirm(`Delete category "${name}"? Manuals inside it will remain preserved.`)) return;
    try {
      const data = await apiFetch(`/api/admin/categories/${id}`, { method: 'DELETE' });
      toast(data.message, 'success');
      loadCategories();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  // Manuals
  async function loadManuals() {
    const params = new URLSearchParams();
    const s = document.getElementById('admManualSearch').value.trim();
    const c = document.getElementById('admManualCatFilter').value;
    const st = document.getElementById('admManualStatusFilter').value;
    if (s) params.set('search', s);
    if (c) params.set('category_id', c);
    if (st) params.set('status_filter', st);

    const data = await apiFetch(`/api/admin/manuals?${params.toString()}`);
    manualsCache = data.manuals;
    const body = document.getElementById('manualsTableBody');
    body.innerHTML = manualsCache.length
      ? manualsCache
          .map(
            (m) => `
      <tr>
        <td>
          <strong>${esc(m.title)}</strong><br>
          <small style="color:var(--muted);">${esc(m.manual_code)} • ${esc((m.short_description || '').slice(0, 72))}…</small>
        </td>
        <td>${esc(m.category_name)}</td>
        <td>${esc(m.difficulty_level)}<br><small style="color:var(--muted);">${m.page_count} pages • ${m.pdf_size_kb} KB</small></td>
        <td><strong>${m.download_count}</strong></td>
        <td><span class="badge ${m.status === 'Published' ? 'badge-published' : 'badge-draft'}">${esc(m.status)}</span></td>
        <td>
          <div class="table-actions">
            <button class="btn btn-soft btn-sm" onclick="NNAdmin.openDescModal(${m.id})">Edit Desc</button>
            <button class="btn btn-secondary btn-sm" onclick="NNAdmin.openEditModal(${m.id})">Edit</button>
            <button class="btn btn-secondary btn-sm" onclick="NNAdmin.copyShareLink(${m.id})">Copy Link</button>
            <a class="btn btn-secondary btn-sm" href="/api/admin/manuals/${m.id}/pdf" target="_blank">PDF</a>
            <button class="btn btn-secondary btn-sm" onclick="NNAdmin.toggleManualStatus(${m.id}, '${m.status === 'Published' ? 'Draft' : 'Published'}')">
              ${m.status === 'Published' ? 'Unpublish' : 'Publish'}
            </button>
            <button class="btn btn-secondary btn-sm" style="color:var(--danger);" onclick="NNAdmin.deleteManual(${m.id})">Delete</button>
          </div>
        </td>
      </tr>`
          )
          .join('')
      : '<tr><td colspan="6" style="text-align:center;color:var(--muted);padding:24px;">No manuals found.</td></tr>';
  }

  // Add New Manual
  document.getElementById('addManualForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = document.getElementById('addManualBtn');
    btn.disabled = true;
    btn.textContent = 'Uploading & Saving...';
    const formData = new FormData(e.target);
    try {
      const data = await apiFetch('/api/admin/manuals', { method: 'POST', body: formData });
      e.target.reset();
      boxAlert('addManualAlert', data.message, 'success');
      toast('New manual published to the library!', 'success');
      loadManuals();
      loadDashboard();
    } catch (err) {
      boxAlert('addManualAlert', err.message, 'error');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Save Manual & Publish';
    }
  });

  // Dedicated Description Management (no PDF re-upload)
  function openDescModal(id) {
    const m = manualsCache.find((x) => x.id === id);
    if (!m) return;
    document.getElementById('descModalAlert').innerHTML = '';
    document.getElementById('descManualId').value = m.id;
    document.getElementById('descManualTitle').textContent = m.title;
    document.getElementById('descShortInput').value = m.short_description;
    document.getElementById('descDetailInput').value = m.detailed_description || '';
    openModal('descModal');
  }

  document.getElementById('descEditForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = document.getElementById('descManualId').value;
    try {
      const data = await apiFetch(`/api/admin/manuals/${id}/description`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          short_description: document.getElementById('descShortInput').value.trim(),
          detailed_description: document.getElementById('descDetailInput').value.trim(),
        }),
      });
      closeModal('descModal');
      toast(data.message, 'success');
      loadManuals();
    } catch (err) {
      boxAlert('descModalAlert', err.message, 'error');
    }
  });

  // Full Manual Edit Modal
  function openEditModal(id) {
    const m = manualsCache.find((x) => x.id === id);
    if (!m) return;
    document.getElementById('editManualAlert').innerHTML = '';
    document.getElementById('editId').value = m.id;
    document.getElementById('editTitle').value = m.title;
    document.getElementById('editCategory').value = m.category_id || '';
    document.getElementById('editShortDesc').value = m.short_description;
    document.getElementById('editDetailDesc').value = m.detailed_description || '';
    document.getElementById('editPages').value = m.page_count;
    document.getElementById('editLevel').value = m.difficulty_level;
    document.getElementById('editAuthor').value = m.author;
    document.getElementById('editPubDate').value = m.publication_date || '';
    document.getElementById('editTags').value = m.tags || '';
    document.getElementById('editStatus').value = m.status;
    document.getElementById('editPdf').value = '';
    document.getElementById('editCover').value = '';
    openModal('editManualModal');
  }

  document.getElementById('editManualForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = document.getElementById('editId').value;
    const fd = new FormData();
    fd.append('title', document.getElementById('editTitle').value.trim());
    fd.append('category_id', document.getElementById('editCategory').value);
    fd.append('short_description', document.getElementById('editShortDesc').value.trim());
    fd.append('detailed_description', document.getElementById('editDetailDesc').value.trim());
    fd.append('page_count', document.getElementById('editPages').value);
    fd.append('difficulty_level', document.getElementById('editLevel').value);
    fd.append('author', document.getElementById('editAuthor').value.trim());
    fd.append('publication_date', document.getElementById('editPubDate').value);
    fd.append('tags', document.getElementById('editTags').value.trim());
    fd.append('status_val', document.getElementById('editStatus').value);
    const pdfFile = document.getElementById('editPdf').files[0];
    if (pdfFile) fd.append('pdf_file', pdfFile);
    const coverFile = document.getElementById('editCover').files[0];
    if (coverFile) fd.append('cover_image', coverFile);

    try {
      const data = await apiFetch(`/api/admin/manuals/${id}`, { method: 'PUT', body: fd });
      closeModal('editManualModal');
      toast(data.message, 'success');
      loadManuals();
    } catch (err) {
      boxAlert('editManualAlert', err.message, 'error');
    }
  });

  async function toggleManualStatus(id, nextStatus) {
    try {
      const data = await apiFetch(`/api/admin/manuals/${id}/status`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: nextStatus }),
      });
      toast(data.message, 'success');
      loadManuals();
      loadDashboard();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  async function deleteManual(id) {
    const m = manualsCache.find((x) => x.id === id);
    if (!m) return;
    if (!confirm(`Delete "${m.title}"?\n\nHistorical student enquiry and download records will remain preserved.`)) return;
    try {
      const data = await apiFetch(`/api/admin/manuals/${id}`, { method: 'DELETE' });
      toast(data.message, 'success');
      loadManuals();
      loadDashboard();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  // Enquiries
  function enquiryParams() {
    const p = new URLSearchParams();
    const s = document.getElementById('enqSearch').value.trim();
    const c = document.getElementById('enqCourseFilter').value;
    const loc = document.getElementById('enqLocationFilter').value.trim();
    const df = document.getElementById('enqDateFrom').value;
    const dt = document.getElementById('enqDateTo').value;
    if (s) p.set('search', s);
    if (c) p.set('course', c);
    if (loc) p.set('location', loc);
    if (df) p.set('date_from', df);
    if (dt) p.set('date_to', dt);
    return p.toString();
  }

  async function loadEnquiries() {
    const data = await apiFetch(`/api/admin/enquiries?${enquiryParams()}`);
    enquiriesCache = data.enquiries;
    const courseSel = document.getElementById('enqCourseFilter');
    const curCourse = courseSel.value;
    courseSel.innerHTML = `<option value="">All Courses</option>` +
      data.courses.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
    courseSel.value = curCourse;

    const body = document.getElementById('enquiriesTableBody');
    body.innerHTML = enquiriesCache.length
      ? enquiriesCache
          .map(
            (e) => `
      <tr>
        <td><strong>${esc(e.enquiry_id)}</strong></td>
        <td>${esc(e.full_name)}</td>
        <td>${esc(e.mobile_number)}</td>
        <td>${esc(e.email)}</td>
        <td>${esc(e.course_interested)}</td>
        <td>${esc(e.qualification)}</td>
        <td>${esc(e.city_location)}</td>
        <td>${esc(e.created_at.slice(0, 10))}</td>
        <td>
          <select class="select" style="padding:5px 8px;font-size:0.82rem;min-width:110px;" onchange="NNAdmin.updateEnquiryStatus(${e.id}, this.value)">
            ${['New', 'Contacted', 'Follow-Up', 'Enrolled', 'Closed'].map((s) => `<option value="${s}" ${e.status === s ? 'selected' : ''}>${s}</option>`).join('')}
          </select>
        </td>
        <td><button class="btn btn-secondary btn-sm" onclick="NNAdmin.viewEnquiry(${e.id})">View</button></td>
      </tr>`
          )
          .join('')
      : '<tr><td colspan="10" style="text-align:center;color:var(--muted);padding:24px;">No student enquiries yet.</td></tr>';
  }

  async function updateEnquiryStatus(id, status) {
    try {
      const data = await apiFetch(`/api/admin/enquiries/${id}/status`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status }),
      });
      toast(data.message, 'success');
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  function viewEnquiry(id) {
    const e = enquiriesCache.find((x) => x.id === id);
    if (!e) return;
    document.getElementById('enqDetailBody').innerHTML = `
      <div style="display:grid;gap:10px;font-size:0.95rem;">
        <div><strong>Enquiry ID:</strong> ${esc(e.enquiry_id)}</div>
        <div><strong>Full Name:</strong> ${esc(e.full_name)}</div>
        <div><strong>Mobile:</strong> ${esc(e.mobile_number)}</div>
        <div><strong>Email:</strong> ${esc(e.email)}</div>
        <div><strong>Course Interested In:</strong> ${esc(e.course_interested)}</div>
        <div><strong>City / Location:</strong> ${esc(e.city_location)}</div>
        <div><strong>Qualification:</strong> ${esc(e.qualification)}</div>
        <div><strong>Status:</strong> <span class="badge badge-new">${esc(e.status)}</span></div>
        <div><strong>Submitted At:</strong> ${esc(e.created_at)}</div>
      </div>
    `;
    openModal('enqDetailModal');
  }

  function exportEnquiries() {
    window.location.href = `/api/admin/enquiries/export?${enquiryParams()}`;
  }

  // Downloads
  function downloadParams() {
    const p = new URLSearchParams();
    const s = document.getElementById('dlSearch').value.trim();
    const c = document.getElementById('dlCatFilter').value;
    const df = document.getElementById('dlDateFrom').value;
    const dt = document.getElementById('dlDateTo').value;
    if (s) p.set('search', s);
    if (c) p.set('category', c);
    if (df) p.set('date_from', df);
    if (dt) p.set('date_to', dt);
    return p.toString();
  }

  async function loadDownloads() {
    const data = await apiFetch(`/api/admin/downloads?${downloadParams()}`);
    const catSel = document.getElementById('dlCatFilter');
    const curCat = catSel.value;
    catSel.innerHTML = `<option value="">All Categories</option>` +
      data.categories.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
    catSel.value = curCat;

    const body = document.getElementById('downloadsTableBody');
    body.innerHTML = data.downloads.length
      ? data.downloads
          .map(
            (d) => `
      <tr>
        <td><strong>${esc(d.download_record_id)}</strong></td>
        <td>${esc(d.visitor_name)}</td>
        <td>${esc(d.mobile_number)}</td>
        <td>${esc(d.email)}</td>
        <td>${esc(d.manual_title_snapshot)}</td>
        <td>${esc(d.category_name_snapshot)}</td>
        <td>${esc(d.created_at)}</td>
      </tr>`
          )
          .join('')
      : '<tr><td colspan="7" style="text-align:center;color:var(--muted);padding:24px;">No download records yet.</td></tr>';
  }

  function exportDownloads() {
    window.location.href = `/api/admin/downloads/export?${downloadParams()}`;
  }

  // Website Settings CMS
  const SETTING_KEYS = [
    'institute_name', 'tagline', 'homepage_intro', 'institute_description',
    'contact_number', 'contact_email', 'contact_location',
    'announcement_enabled', 'announcement_banner', 'footer_text', 'courses_json',
  ];

  async function loadSettings() {
    const data = await apiFetch('/api/admin/settings');
    SETTING_KEYS.forEach((k) => {
      const el = document.getElementById(`set_${k}`);
      if (el && data.settings[k]) el.value = data.settings[k].setting_value;
    });
  }

  document.getElementById('settingsForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const payload = {};
    SETTING_KEYS.forEach((k) => {
      const el = document.getElementById(`set_${k}`);
      if (el) payload[k] = el.value;
    });
    try {
      const data = await apiFetch('/api/admin/settings', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ settings: payload }),
      });
      boxAlert('settingsAlert', data.message, 'success');
    } catch (err) {
      boxAlert('settingsAlert', err.message, 'error');
    }
  });

  // Change Password inside Dashboard
  document.getElementById('dashPwForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const data = await apiFetch('/api/admin/change-password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          current_password: document.getElementById('dCurPw').value,
          new_password: document.getElementById('dNewPw').value,
          confirm_password: document.getElementById('dConfirmPw').value,
        }),
      });
      e.target.reset();
      boxAlert('dashPwAlert', data.message, 'success');
    } catch (err) {
      boxAlert('dashPwAlert', err.message, 'error');
    }
  });

  // Initial load
  loadCategories();
  loadDashboard();

  async function copyShareLink(manualId) {
    const shareUrl = `${window.location.origin}/manuals/${manualId}`;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(shareUrl);
      } else {
        const tmp = document.createElement('input');
        tmp.value = shareUrl;
        document.body.appendChild(tmp);
        tmp.select();
        document.execCommand('copy');
        tmp.remove();
      }
      toast(`Shareable link copied: ${shareUrl}`, 'success');
    } catch {
      window.prompt('Copy this shareable manual link:', shareUrl);
    }
  }

  return {
    switchPanel,
    copyShareLink,
    closeModal,
    loadManuals,
    openDescModal,
    openEditModal,
    toggleManualStatus,
    deleteManual,
    deleteCategory,
    loadEnquiries,
    updateEnquiryStatus,
    viewEnquiry,
    exportEnquiries,
    loadDownloads,
    exportDownloads,
  };
})();
