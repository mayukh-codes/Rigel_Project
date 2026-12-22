/* Shared Story & Application Form Handlers — Maa by Rigel Foundation */
(function () {
  const escHtml = (s) =>
    String(s ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    }[c]));

  let storyModalOpenedAt = Date.now();
  let appModalOpenedAt = Date.now();

  window.loadStories = async function () {
    const row = document.getElementById('storiesRow');
    if (!row) return;
    try {
      const res = await fetch('api/get_stories.php');
      const stories = await res.json();
      if (!Array.isArray(stories) || stories.length === 0) {
        row.innerHTML = '<p>No stories published yet.</p>';
        return;
      }
      row.innerHTML = stories
        .map((story) => {
          const rawName = (story.name || '').trim();
          const first = rawName ? rawName.split(/\s+/)[0] : 'Anonymous';
          return `<div class="story-card-sm"><p>"${escHtml(story.text)}"</p><div class="author">${escHtml(first)}</div></div>`;
        })
        .join('');
    } catch (_) {
      row.innerHTML = '<p>Stories could not be loaded.</p>';
    }
  };

  window.openApplicationModal = function (type, title) {
    const modal = document.getElementById('applicationModal');
    if (!modal) return;
    const typeInput = document.getElementById('app-type');
    const titleEl = document.getElementById('appModalTitle');
    if (typeInput) typeInput.value = type || 'volunteer';
    if (titleEl && title) titleEl.textContent = title;
    appModalOpenedAt = Date.now();
    modal.classList.remove('hidden');
  };

  document.addEventListener('DOMContentLoaded', () => {
    window.loadStories();

    const storyForm = document.getElementById('storyForm');
    if (storyForm) {
      storyModalOpenedAt = Date.now();
      storyForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const payload = {
          name: (document.getElementById('storyName')?.value || '').trim(),
          text: (document.getElementById('storyText')?.value || '').trim(),
          website: document.getElementById('storyWebsite')?.value || '',
          _form_ts: storyModalOpenedAt,
          consent: Boolean(document.getElementById('storyConsent')?.checked),
          ageConsent: Boolean(document.getElementById('storyAgeConsent')?.checked),
        };
        await fetch('api/add_story.php', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
      });
    }

    const appForm = document.getElementById('applicationForm');
    if (appForm) {
      appForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const payload = {
          type: document.getElementById('app-type')?.value || 'volunteer',
          name: (document.getElementById('app-name')?.value || '').trim(),
          email: (document.getElementById('app-email')?.value || '').trim(),
          details: (document.getElementById('app-details')?.value || '').trim(),
          website: document.getElementById('app-website')?.value || '',
          _form_ts: appModalOpenedAt,
        };
        await fetch('api/submit_form.php', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
      });
    }
  });
})();

// Modal open/close wiring (no inline onclick)
document.addEventListener('DOMContentLoaded', () => {
  const submitModal = document.getElementById('submitModal');
  const openBtn = document.getElementById('openStoryModalBtn');
  const closeBtn = document.getElementById('closeStoryModalBtn');

  if (openBtn && submitModal) {
    openBtn.addEventListener('click', () => {
      submitModal.classList.remove('hidden');
    });
  }
  if (closeBtn && submitModal) {
    closeBtn.addEventListener('click', () => submitModal.classList.add('hidden'));
  }
  if (submitModal) {
    submitModal.addEventListener('click', (e) => {
      if (e.target === submitModal) submitModal.classList.add('hidden');
    });
  }
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && submitModal && !submitModal.classList.contains('hidden')) {
      submitModal.classList.add('hidden');
    }
  });
});
