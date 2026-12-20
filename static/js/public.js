/* Neural Nexus AI Institute — Public Website Interactivity */

window.NNPublic = (function () {
  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function showAlert(containerId, message, type) {
    const el = document.getElementById(containerId);
    if (!el) return;
    el.innerHTML = `<div class="alert alert-${type || 'info'}">${esc(message)}</div>`;
  }

  function clearAlert(containerId) {
    const el = document.getElementById(containerId);
    if (el) el.innerHTML = '';
  }

  function openModal(id) {
    const el = document.getElementById(id);
    if (el) el.classList.add('open');
  }

  function closeModal(id) {
    const el = document.getElementById(id);
    if (el) el.classList.remove('open');
  }

  // Close modal when clicking backdrop
  document.addEventListener('click', (e) => {
    if (e.target.classList && e.target.classList.contains('modal-backdrop')) {
      e.target.classList.remove('open');
    }
  });

  // Mobile nav toggle
  const menuBtn = document.getElementById('mobileMenuBtn');
  const navLinks = document.getElementById('navLinks');
  if (menuBtn && navLinks) {
    menuBtn.addEventListener('click', () => navLinks.classList.toggle('open'));
  }

  // Prefill course dropdown from Program card click
  function prefillCourse(courseName) {
    const sel = document.getElementById('enqCourse');
    if (!sel) return;
    for (const opt of sel.options) {
      if (opt.value.toLowerCase() === courseName.toLowerCase()) {
        sel.value = opt.value;
        break;
      }
    }
  }

  // Generate unique submission key to prevent accidental double clicks
  function newSubmissionKey() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return 'sub_' + Date.now() + '_' + Math.random().toString(36).slice(2, 10);
  }

  // Student Enquiry Form handler
  const enquiryForm = document.getElementById('enquiryForm');
  let activeSubKey = newSubmissionKey();
  if (enquiryForm) {
    enquiryForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      clearAlert('enquiryAlert');
      const btn = document.getElementById('enqSubmitBtn');
      btn.disabled = true;
      btn.textContent = 'Submitting...';

      const payload = {
        full_name: document.getElementById('enqFullName').value.trim(),
        mobile_number: document.getElementById('enqMobile').value.trim(),
        email: document.getElementById('enqEmail').value.trim(),
        course_interested: document.getElementById('enqCourse').value,
        city_location: document.getElementById('enqCity').value.trim(),
        qualification: document.getElementById('enqQualification').value.trim(),
        submission_key: activeSubKey,
      };

      try {
        const res = await fetch('/api/public/enquiries', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!res.ok) {
          showAlert('enquiryAlert', data.detail || 'Could not submit enquiry. Please check your details.', 'error');
        } else {
          showAlert('enquiryAlert', data.message, 'success');
          enquiryForm.reset();
          activeSubKey = newSubmissionKey();
        }
      } catch (err) {
        showAlert('enquiryAlert', 'Network error while submitting enquiry. Please try again.', 'error');
      } finally {
        btn.disabled = false;
        btn.textContent = 'Submit Registration / Enquiry';
      }
    });
  }

  // Mandatory PDF Download Registration Modal
  function openDownloadModal(manualId, manualTitle) {
    clearAlert('downloadAlert');
    document.getElementById('downloadManualId').value = manualId;
    document.getElementById('downloadManualName').textContent = manualTitle;
    document.getElementById('downloadRegForm').reset();
    openModal('downloadModal');
  }

  const dlForm = document.getElementById('downloadRegForm');
  if (dlForm) {
    dlForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      clearAlert('downloadAlert');
      const manualId = document.getElementById('downloadManualId').value;
      const btn = document.getElementById('dlSubmitBtn');
      btn.disabled = true;
      btn.textContent = 'Preparing PDF...';

      const payload = {
        full_name: document.getElementById('dlFullName').value.trim(),
        mobile_number: document.getElementById('dlMobile').value.trim(),
        email: document.getElementById('dlEmail').value.trim(),
      };

      try {
        const res = await fetch(`/api/public/manuals/${manualId}/request-download`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!res.ok) {
          showAlert('downloadAlert', data.detail || 'Please check your registration details.', 'error');
        } else {
          showAlert('downloadAlert', data.message, 'success');
          // Trigger browser download via short-lived single-use authorized token
          const link = document.createElement('a');
          link.href = data.download_url;
          link.style.display = 'none';
          document.body.appendChild(link);
          link.click();
          link.remove();
          dlForm.reset();
        }
      } catch (err) {
        showAlert('downloadAlert', 'Unable to prepare download right now. Please try again.', 'error');
      } finally {
        btn.disabled = false;
        btn.textContent = 'Verify & Download PDF';
      }
    });
  }

  // Manual Detail Modal
  async function openManualDetails(manualId) {
    const body = document.getElementById('detailModalBody');
    body.innerHTML = '<p style="color:var(--muted);">Loading manual details…</p>';
    openModal('detailModal');
    try {
      const res = await fetch(`/api/public/manuals/${manualId}`);
      const m = await res.json();
      if (!res.ok) {
        body.innerHTML = `<div class="alert alert-error">${esc(m.detail || 'Manual not found.')}</div>`;
        return;
      }
      const tagsHtml = (m.tags || '')
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean)
        .map((t) => `<span class="pill-blue">${esc(t)}</span>`)
        .join(' ');
      const updated = (m.updated_at || m.publication_date || '').slice(0, 10);
      body.innerHTML = `
        <div style="display:grid;grid-template-columns:1fr;gap:16px;">
          <div style="border-radius:14px;overflow:hidden;max-height:240px;background:var(--bg-soft);">
            <img src="${esc(m.cover_url || '/static/img/logo.svg')}" alt="${esc(m.title)}" style="width:100%;height:240px;object-fit:cover;" />
          </div>
          <div>
            <span class="manual-cat">${esc(m.category_name)}</span>
            <h3 class="modal-title" style="margin-top:4px;">${esc(m.title)}</h3>
            <div style="display:flex;flex-wrap:wrap;gap:12px;font-size:0.86rem;color:var(--muted);margin-bottom:14px;">
              <span><strong style="color:var(--navy);">Level:</strong> ${esc(m.difficulty_level)}</span>
              <span><strong style="color:var(--navy);">Pages:</strong> ${m.page_count}</span>
              <span><strong style="color:var(--navy);">Author:</strong> ${esc(m.author)}</span>
              <span><strong style="color:var(--navy);">Updated:</strong> ${esc(updated)}</span>
              <span><strong style="color:var(--navy);">Size:</strong> ${m.pdf_size_kb} KB</span>
            </div>
            <p style="margin:0 0 10px;color:var(--navy);font-weight:500;">${esc(m.short_description)}</p>
            ${m.detailed_description ? `<p style="margin:0 0 14px;color:var(--navy-soft);font-size:0.95rem;">${esc(m.detailed_description)}</p>` : ''}
            ${tagsHtml ? `<div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:18px;">${tagsHtml}</div>` : ''}
            <div style="display:flex;gap:10px;flex-wrap:wrap;">
              <button type="button" class="btn btn-primary" style="flex:1;min-width:180px;" onclick="NNPublic.closeModal('detailModal'); NNPublic.openDownloadModal(${m.id}, '${esc(m.title).replace(/&#39;/g, "\\'")}')">
                Download PDF Manual
              </button>
              <button type="button" class="btn btn-secondary" onclick="NNPublic.copyManualLink(${m.id}, this)">
                Copy Share Link
              </button>
            </div>
          </div>
        </div>
      `;
    } catch (err) {
      body.innerHTML = '<div class="alert alert-error">Failed to load manual details.</div>';
    }
  }

  // Library Page Filtering & Rendering
  function initLibraryPage() {
    const searchEl = document.getElementById('libSearch');
    const catEl = document.getElementById('libCategory');
    const levelEl = document.getElementById('libLevel');
    const sortEl = document.getElementById('libSort');
    const grid = document.getElementById('manualsGrid');
    const countText = document.getElementById('libCountText');
    const totalEl = document.getElementById('libTotalCount');
    const chips = document.querySelectorAll('#categoryChips .chip');

    let timer = null;

    async function loadManuals() {
      const params = new URLSearchParams();
      if (searchEl.value.trim()) params.set('search', searchEl.value.trim());
      if (catEl.value) params.set('category_id', catEl.value);
      if (levelEl.value) params.set('level', levelEl.value);
      if (sortEl.value) params.set('sort', sortEl.value);

      countText.textContent = 'Updating library…';
      try {
        const res = await fetch(`/api/public/manuals?${params.toString()}`);
        const data = await res.json();
        totalEl.textContent = data.total_available;
        countText.textContent = `Showing ${data.count} manual${data.count === 1 ? '' : 's'}`;

        if (!data.manuals.length) {
          grid.innerHTML = `
            <div class="empty-state" style="grid-column:1 / -1;">
              <h3 style="margin:0 0 6px;color:var(--navy);">No matching manuals found</h3>
              <p style="margin:0;">Try clearing your search or selecting another category.</p>
            </div>
          `;
          return;
        }

        grid.innerHTML = data.manuals
          .map((m) => {
            const safeTitleAttr = esc(m.title).replace(/&#39;/g, "\\'");
            const updated = (m.updated_at || m.publication_date || '').slice(0, 10);
            return `
              <article class="manual-card">
                <div class="manual-cover">
                  <img src="${esc(m.cover_url || '/static/img/logo.svg')}" alt="${esc(m.title)}" loading="lazy" />
                  <span class="manual-level-badge">${esc(m.difficulty_level)}</span>
                </div>
                <div class="manual-body">
                  <div class="manual-cat">${esc(m.category_name)}</div>
                  <h3>${esc(m.title)}</h3>
                  <p class="manual-desc">${esc(m.short_description)}</p>
                  <div class="manual-meta">
                    <span>${m.page_count} pages</span>
                    <span>Updated ${esc(updated)}</span>
                  </div>
                  <div class="manual-actions">
                    <button type="button" class="btn btn-secondary btn-sm" onclick="NNPublic.openManualDetails(${m.id})">Details</button>
                    <button type="button" class="btn btn-primary btn-sm" onclick="NNPublic.openDownloadModal(${m.id}, '${safeTitleAttr}')">Download PDF</button>
                  </div>
                </div>
              </article>
            `;
          })
          .join('');
      } catch (err) {
        countText.textContent = 'Error loading manuals.';
      }
    }

    searchEl.addEventListener('input', () => {
      clearTimeout(timer);
      timer = setTimeout(loadManuals, 220);
    });
    catEl.addEventListener('change', () => {
      chips.forEach((c) => c.classList.toggle('active', c.dataset.cat === catEl.value));
      loadManuals();
    });
    levelEl.addEventListener('change', loadManuals);
    sortEl.addEventListener('change', loadManuals);

    chips.forEach((chip) => {
      chip.addEventListener('click', () => {
        catEl.value = chip.dataset.cat;
        chips.forEach((c) => c.classList.toggle('active', c === chip));
        loadManuals();
      });
    });

    loadManuals();

    // Auto-open manual detail/download modal when opened via a direct share link (?manual=ID)
    const urlParams = new URLSearchParams(window.location.search);
    const sharedManualId = urlParams.get('manual');
    if (sharedManualId && /^\d+$/.test(sharedManualId)) {
      openManualDetails(Number(sharedManualId));
    }
  }

  async function copyManualLink(manualId, btnEl) {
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
      if (btnEl) {
        const prev = btnEl.textContent;
        btnEl.textContent = 'Link Copied!';
        setTimeout(() => { btnEl.textContent = prev; }, 2000);
      }
    } catch {
      window.prompt('Copy this shareable manual link:', shareUrl);
    }
  }

  return {
    openModal,
    closeModal,
    prefillCourse,
    openDownloadModal,
    openManualDetails,
    copyManualLink,
    initLibraryPage,
  };
})();
