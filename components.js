/* Shared Header & Footer Components — Maa by Rigel Foundation */
(function () {
  const HEADER_HTML = `
    <div class="site-header__inner">
      <a href="index.html" class="site-brand">
        <img src="media/rigel circle logo.webp" alt="Maa by Rigel" width="36" height="36">
        <span>Maa by Rigel</span>
      </a>
      <nav aria-label="Primary navigation">
        <ul class="site-nav" id="primary-nav">
          <li><a href="learn.html">Learn</a></li>
          <li><a href="tools.html">Tools</a></li>
          <li><a href="stories.html">Stories</a></li>
          <li><a href="resources.html">Resources</a></li>
          <li><a href="about.html">About</a></li>
          <li><a href="get-involved.html">Get involved</a></li>
        </ul>
      </nav>
      <div class="site-header__actions">
        <a href="tools.html#help-now" class="sos-header-btn" aria-label="Help now and helplines">Help now</a>
        <a href="donate.html" class="btn btn-primary">Donate</a>
        <button type="button" class="nav-toggle" id="nav-toggle" aria-expanded="false" aria-controls="primary-nav" aria-label="Toggle menu">&#9776;</button>
      </div>
    </div>
  `;

  const FOOTER_HTML = `
    <div class="site-footer__inner">
      <div>
        <h3>Maa by Rigel Foundation</h3>
        <p>Menstrual health education, private tools, and community support across India.</p>
      </div>
      <div>
        <h3>Explore</h3>
        <ul>
          <li><a href="learn.html">Learn</a></li>
          <li><a href="tools.html">Tools</a></li>
          <li><a href="stories.html">Stories</a></li>
          <li><a href="resources.html">Resources</a></li>
        </ul>
      </div>
      <div>
        <h3>Organisation</h3>
        <ul>
          <li><a href="about.html">About &amp; Registrations</a></li>
          <li><a href="get-involved.html">Get involved</a></li>
          <li><a href="donate.html">Donate</a></li>
        </ul>
      </div>
    </div>
    <div class="site-footer__legal">
      <p>Information only, not medical advice. See a doctor or ASHA worker if you have symptoms or concerns.</p>
      <p><strong>Rigel Foundation</strong> ([LEGAL_FORM]) · Reg: [REG_NO] · 12A: [REG_NO_12A] · 80G: [REG_NO_80G] · NGO Darpan: [DARPAN_ID] · CSR-1: [CSR1_NO] · FCRA: [FCRA_IF_HELD]</p>
      <p>Address: [ORG_ADDRESS] · Phone: [ORG_PHONE] · General: <a href="mailto:maa@rigelfoundation.org.in">maa@rigelfoundation.org.in</a> · Privacy/Data: [DATA_EMAIL] · Safeguarding: [SAFEGUARDING_EMAIL]</p>
      <p><a href="privacy.html">Privacy Policy</a> · <a href="safeguarding.html">Child Safeguarding Policy</a> · <a href="about.html#registrations">Reports &amp; Registrations</a></p>
    </div>
  `;

  const ANCHOR_REDIRECTS = {
    '#disorders': 'learn.html#disorders',
    '#myths': 'learn.html#myths',
    '#insights-pdf': 'learn.html#insights-pdf',
    '#tracker': 'tools.html#tracker',
    '#qa': 'tools.html#qa',
    '#schemes': 'resources.html#schemes',
    '#teacher-corner': 'resources.html#teacher-corner',
    '#hygiene-kit': 'resources.html#hygiene-kit',
    '#impact': 'about.html#impact',
    '#timeline': 'about.html#timeline',
    '#about-rigel': 'about.html#about-rigel',
    '#team': 'about.html#team',
    '#street-voices': 'stories.html#street-voices',
    '#community': 'stories.html#community',
    '#join': 'get-involved.html#join'
  };

  if (window.location.pathname.endsWith('index.html') || window.location.pathname === '/' || window.location.pathname === '') {
    const target = ANCHOR_REDIRECTS[window.location.hash];
    if (target) {
      window.location.replace(target);
      return;
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    const header = document.getElementById('site-header');
    if (header) {
      header.className = 'site-header';
      header.innerHTML = HEADER_HTML;
      const toggle = document.getElementById('nav-toggle');
      const nav = document.getElementById('primary-nav');
      if (toggle && nav) {
        toggle.addEventListener('click', () => {
          const open = nav.classList.toggle('is-open');
          toggle.setAttribute('aria-expanded', String(open));
        });
      }
    }
    const footer = document.getElementById('site-footer');
    if (footer) {
      footer.className = 'site-footer';
      footer.innerHTML = FOOTER_HTML;
    }
  });
})();
