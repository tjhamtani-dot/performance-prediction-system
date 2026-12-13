/**
 * AI-Based Student Performance Prediction System
 * Modern Vanilla JavaScript Enhancements (Zero external dependencies)
 */

document.addEventListener('DOMContentLoaded', () => {
  initThemeToggle();
  initToasts();
  initMobileNav();
  initMotion();
  initAnimatedCounters();
  initDonutChart();
  initConfidenceGauges();
  initPredictForm();
  initPredictPresets();
  initCsvDropzone();
  initTableFeatures();
  initQuickFillLogin();
  initLoginForm();
});

/* ==========================================================================
   1. Theme Toggle (Light / Dark Mode with Persistence)
   ========================================================================== */
function initThemeToggle() {
  const toggleBtn = document.getElementById('theme-toggle-btn');
  const storedTheme = localStorage.getItem('theme');
  const systemPrefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
  
  let currentTheme = storedTheme || (systemPrefersDark ? 'dark' : 'light');
  applyTheme(currentTheme);

  if (toggleBtn) {
    toggleBtn.addEventListener('click', () => {
      currentTheme = currentTheme === 'dark' ? 'light' : 'dark';
      localStorage.setItem('theme', currentTheme);
      applyTheme(currentTheme);
    });
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    if (!toggleBtn) return;
    if (theme === 'dark') {
      toggleBtn.innerHTML = `
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="5"></circle>
          <line x1="12" y1="1" x2="12" y2="3"></line>
          <line x1="12" y1="21" x2="12" y2="23"></line>
          <line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line>
          <line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line>
          <line x1="1" y1="12" x2="3" y2="12"></line>
          <line x1="21" y1="12" x2="23" y2="12"></line>
          <line x1="4.22" y1="19.78" x2="5.64" y2="18.36"></line>
          <line x1="18.36" y1="5.64" x2="19.78" y2="4.22"></line>
        </svg>
      `;
      toggleBtn.title = 'Switch to light mode';
      toggleBtn.setAttribute('aria-label', 'Switch to light mode');
    } else {
      toggleBtn.innerHTML = `
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>
        </svg>
      `;
      toggleBtn.title = 'Switch to dark mode';
      toggleBtn.setAttribute('aria-label', 'Switch to dark mode');
    }
  }
}

/* ==========================================================================
   2. Flash Toast Notifications
   ========================================================================== */
function initToasts() {
  const container = document.getElementById('toast-container');
  if (!container) return;

  const flashes = container.querySelectorAll('.toast');
  flashes.forEach((toast) => {
    if (!toast.querySelector('.toast-close')) {
      const closeBtn = document.createElement('button');
      closeBtn.className = 'toast-close';
      closeBtn.type = 'button';
      closeBtn.setAttribute('aria-label', 'Close notification');
      closeBtn.innerHTML = '&times;';
      closeBtn.addEventListener('click', () => dismissToast(toast));
      toast.appendChild(closeBtn);
    }

    let timer = setTimeout(() => dismissToast(toast), 5000);

    toast.addEventListener('mouseenter', () => clearTimeout(timer));
    toast.addEventListener('mouseleave', () => {
      timer = setTimeout(() => dismissToast(toast), 3000);
    });
  });
}

function dismissToast(toast) {
  toast.classList.add('toast-hide');
  setTimeout(() => {
    toast.remove();
  }, 350);
}

/* ==========================================================================
   3. Mobile Navigation Toggle
   ========================================================================== */
function initMobileNav() {
  const toggleBtn = document.getElementById('nav-toggle');
  const navMenu = document.getElementById('nav-menu');
  if (!toggleBtn || !navMenu) return;

  toggleBtn.addEventListener('click', () => {
    const isExpanded = toggleBtn.getAttribute('aria-expanded') === 'true';
    toggleBtn.setAttribute('aria-expanded', !isExpanded);
    navMenu.classList.toggle('nav-open');
  });

  document.addEventListener('click', (e) => {
    if (!toggleBtn.contains(e.target) && !navMenu.contains(e.target) && navMenu.classList.contains('nav-open')) {
      toggleBtn.setAttribute('aria-expanded', 'false');
      navMenu.classList.remove('nav-open');
    }
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && navMenu.classList.contains('nav-open')) {
      toggleBtn.setAttribute('aria-expanded', 'false');
      navMenu.classList.remove('nav-open');
      toggleBtn.focus();
    }
  });
}

/* ==========================================================================
   3b. Purposeful GSAP Motion (transform & opacity only, reduced-motion safe)
   ========================================================================== */
function initMotion() {
  if (typeof gsap === 'undefined') return;

  const mm = gsap.matchMedia();
  mm.add('(prefers-reduced-motion: no-preference)', () => {
    const cards = document.querySelectorAll('[data-animate="card"], main .stat-card, main > .card, main section.card');
    if (cards.length) {
      gsap.from(cards, {
        opacity: 0,
        y: 10,
        duration: 0.36,
        stagger: 0.045,
        ease: 'power2.out',
        clearProps: 'transform,opacity'
      });
    }

    const verdict = document.querySelector('.verdict-banner');
    if (verdict) {
      gsap.from(verdict, {
        opacity: 0,
        y: 12,
        duration: 0.42,
        ease: 'power2.out',
        clearProps: 'transform,opacity'
      });
    }
  });
}

/* ==========================================================================
   4. Animated Number Count-Up
   ========================================================================== */
function initAnimatedCounters() {
  const statNums = document.querySelectorAll('[data-counter]');
  if (!statNums.length) return;

  const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  statNums.forEach((el) => {
    const target = parseFloat(el.getAttribute('data-counter'));
    if (isNaN(target)) return;

    const isFloat = target % 1 !== 0;
    if (prefersReduced) {
      el.textContent = isFloat ? target.toFixed(1) : Math.round(target);
      return;
    }

    if (typeof gsap !== 'undefined') {
      const counter = { val: 0 };
      gsap.to(counter, {
        val: target,
        duration: 0.7,
        ease: 'power2.out',
        onUpdate: () => {
          el.textContent = isFloat ? counter.val.toFixed(1) : Math.round(counter.val);
        }
      });
      return;
    }

    const duration = 700;
    const startTime = performance.now();

    function update(now) {
      const elapsed = now - startTime;
      const progress = Math.min(elapsed / duration, 1);
      const ease = 1 - Math.pow(1 - progress, 3);
      const current = target * ease;

      el.textContent = isFloat ? current.toFixed(1) : Math.round(current);

      if (progress < 1) {
        requestAnimationFrame(update);
      } else {
        el.textContent = isFloat ? target.toFixed(1) : target;
      }
    }

    requestAnimationFrame(update);
  });
}

/* ==========================================================================
   5. Interactive SVG Donut / Ring Chart (Dashboard)
   ========================================================================== */
function initDonutChart() {
  const container = document.getElementById('donut-chart');
  if (!container) return;

  const high = parseInt(container.getAttribute('data-high') || '0', 10);
  const avg = parseInt(container.getAttribute('data-avg') || '0', 10);
  const risk = parseInt(container.getAttribute('data-risk') || '0', 10);
  const total = high + avg + risk;

  if (total === 0) {
    container.innerHTML = '<div class="chart-empty">No assessed students yet</div>';
    return;
  }

  const data = [
    { label: 'High', count: high, color: 'var(--high)', class: 'High' },
    { label: 'Average', count: avg, color: 'var(--avg)', class: 'Average' },
    { label: 'At-Risk', count: risk, color: 'var(--risk)', class: 'At-Risk' }
  ];

  const size = 180;
  const strokeWidth = 22;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;

  let currentOffset = 0;
  let segmentsSvg = '';

  data.forEach((item) => {
    const ratio = item.count / total;
    const dashLength = circumference * ratio;
    const dashOffset = -currentOffset;

    if (item.count > 0) {
      segmentsSvg += `
        <circle
          cx="${size / 2}" cy="${size / 2}" r="${radius}"
          fill="none"
          stroke="${item.color}"
          stroke-width="${strokeWidth}"
          stroke-dasharray="${dashLength} ${circumference - dashLength}"
          stroke-dashoffset="${dashOffset}"
          class="donut-segment segment-${item.class.toLowerCase()}"
          data-label="${item.label}"
          data-count="${item.count}"
          data-pct="${Math.round(ratio * 100)}"
          tabindex="0"
          role="img"
          aria-label="${item.label}: ${item.count} (${Math.round(ratio * 100)}%)"
        />
      `;
    }
    currentOffset += dashLength;
  });

  const svg = `
    <div class="donut-chart-wrapper">
      <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" class="donut-svg">
        <circle cx="${size / 2}" cy="${size / 2}" r="${radius}" fill="none" stroke="var(--line)" stroke-width="${strokeWidth}" />
        <g transform="rotate(-90 ${size / 2} ${size / 2})">
          ${segmentsSvg}
        </g>
        <text id="donut-center-num" x="50%" y="48%" text-anchor="middle" class="donut-center-total">${total}</text>
        <text id="donut-center-sub" x="50%" y="62%" text-anchor="middle" class="donut-center-label">Assessed</text>
      </svg>
    </div>
  `;

  container.innerHTML = svg;

  // Interactive Hover on Slices
  const segments = container.querySelectorAll('.donut-segment');
  const centerNum = container.querySelector('#donut-center-num');
  const centerSub = container.querySelector('#donut-center-sub');

  segments.forEach((seg) => {
    seg.addEventListener('mouseenter', () => {
      const label = seg.getAttribute('data-label');
      const count = seg.getAttribute('data-count');
      const pct = seg.getAttribute('data-pct');
      if (centerNum && centerSub) {
        centerNum.textContent = count;
        centerSub.textContent = `${label} (${pct}%)`;
      }
    });

    seg.addEventListener('mouseleave', () => {
      if (centerNum && centerSub) {
        centerNum.textContent = total;
        centerSub.textContent = 'Assessed';
      }
    });
  });
}

/* ==========================================================================
   6. Circular Confidence Gauge (Result & My Result)
   ========================================================================== */
function initConfidenceGauges() {
  const gauges = document.querySelectorAll('.gauge-container');
  gauges.forEach((container) => {
    const confidence = parseFloat(container.getAttribute('data-confidence') || '0');
    const category = container.getAttribute('data-category') || 'High';

    const size = 164;
    const strokeWidth = 14;
    const radius = (size - strokeWidth) / 2;
    const arcAngle = 240;
    const arcCircumference = (arcAngle / 360) * (2 * Math.PI * radius);
    const dashOffset = arcCircumference * (1 - confidence);
    const startAngle = 150;

    let strokeColor = 'var(--high)';
    if (category === 'Average') strokeColor = 'var(--avg)';
    if (category === 'At-Risk') strokeColor = 'var(--risk)';

    const svg = `
      <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" class="gauge-svg">
        <circle
          cx="${size / 2}" cy="${size / 2}" r="${radius}"
          fill="none"
          stroke="var(--line)"
          stroke-width="${strokeWidth}"
          stroke-linecap="round"
          stroke-dasharray="${arcCircumference} ${2 * Math.PI * radius}"
          transform="rotate(${startAngle} ${size / 2} ${size / 2})"
        />
        <circle
          cx="${size / 2}" cy="${size / 2}" r="${radius}"
          fill="none"
          stroke="${strokeColor}"
          stroke-width="${strokeWidth}"
          stroke-linecap="round"
          stroke-dasharray="${arcCircumference} ${2 * Math.PI * radius}"
          stroke-dashoffset="${dashOffset}"
          class="gauge-value"
          transform="rotate(${startAngle} ${size / 2} ${size / 2})"
        />
        <text x="50%" y="48%" text-anchor="middle" fill="var(--ink)" style="fill:var(--ink)" class="gauge-text-val">${(confidence * 100).toFixed(1)}%</text>
        <text x="50%" y="64%" text-anchor="middle" fill="var(--muted)" style="fill:var(--muted)" class="gauge-text-label">Confidence</text>
      </svg>
    `;

    container.innerHTML = svg;
  });
}

/* ==========================================================================
   7. Predict Form Sliders & Live Real-Time Validation
   ========================================================================== */
function initPredictForm() {
  const form = document.querySelector('.predict-form');
  if (!form) return;

  const fields = [
    { id: 'attendance', min: 0, max: 100, step: 0.1, label: 'Attendance' },
    { id: 'assignment_score', min: 0, max: 100, step: 0.1, label: 'Assignment score' },
    { id: 'previous_grade', min: 0, max: 100, step: 0.1, label: 'Previous grade' },
    { id: 'study_hours', min: 0, max: 24, step: 0.1, label: 'Study hours per day' }
  ];

  fields.forEach(({ id, min, max, step, label }) => {
    const numInput = document.getElementById(id);
    if (!numInput) return;

    let slider = document.getElementById(`${id}_slider`);
    if (!slider) {
      slider = document.createElement('input');
      slider.type = 'range';
      slider.id = `${id}_slider`;
      slider.min = min;
      slider.max = max;
      slider.step = step;
      slider.value = numInput.value !== '' ? numInput.value : (min + max) / 2;
      slider.className = 'form-range';
      slider.setAttribute('aria-label', `${label} slider`);

      const container = numInput.closest('.field');
      if (container) {
        let sliderSlot = container.querySelector('.slider-slot');
        if (sliderSlot) {
          sliderSlot.appendChild(slider);
        } else {
          container.appendChild(slider);
        }
      }
    }

    numInput.addEventListener('input', () => {
      const val = parseFloat(numInput.value);
      if (!isNaN(val)) {
        slider.value = Math.min(Math.max(val, min), max);
      }
      validateField(numInput, min, max, label);
      updateForecast();
    });

    slider.addEventListener('input', () => {
      numInput.value = slider.value;
      validateField(numInput, min, max, label);
      updateForecast();
    });

    if (numInput.value !== '') {
      slider.value = numInput.value;
    }
  });

  function validateField(input, min, max, label) {
    let errorEl = input.parentNode.querySelector('.field-error-msg');
    const val = parseFloat(input.value);

    if (input.value === '') {
      if (errorEl) errorEl.textContent = '';
      input.classList.remove('is-invalid');
      return true;
    }

    if (isNaN(val) || val < min || val > max) {
      if (!errorEl) {
        errorEl = document.createElement('div');
        errorEl.className = 'field-error-msg';
        input.parentNode.appendChild(errorEl);
      }
      errorEl.textContent = `${label} must be between ${min} and ${max}.`;
      input.classList.add('is-invalid');
      return false;
    } else {
      if (errorEl) errorEl.textContent = '';
      input.classList.remove('is-invalid');
      return true;
    }
  }

  // Live Heuristic Forecast preview
  function updateForecast() {
    const forecastBadge = document.getElementById('live-forecast-badge');
    if (!forecastBadge) return;

    const att = parseFloat(document.getElementById('attendance')?.value) || 0;
    const assign = parseFloat(document.getElementById('assignment_score')?.value) || 0;
    const prev = parseFloat(document.getElementById('previous_grade')?.value) || 0;
    const hours = parseFloat(document.getElementById('study_hours')?.value) || 0;

    const composite = (att * 0.35) + (assign * 0.35) + (prev * 0.20) + (Math.min(hours, 6) * 1.66);

    let est = 'Average';
    let icon = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><line x1="5" y1="12" x2="19" y2="12"/></svg>';
    if (composite >= 76) {
      est = 'High';
      icon = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>';
    } else if (composite < 50) {
      est = 'At-Risk';
      icon = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>';
    }

    forecastBadge.className = `badge ${est}`;
    forecastBadge.innerHTML = `${icon}<span>Forecast: ${est}</span>`;
  }

  form.addEventListener('submit', (e) => {
    let isValid = true;
    fields.forEach(({ id, min, max, label }) => {
      const input = document.getElementById(id);
      if (input && !validateField(input, min, max, label)) {
        isValid = false;
      }
    });

    const submitBtn = form.querySelector('button[type="submit"]');
    if (isValid && submitBtn) {
      submitBtn.disabled = true;
      submitBtn.classList.add('btn-loading');
      submitBtn.innerHTML = `
        <span class="spinner" aria-hidden="true"></span>
        <span>Running prediction...</span>
      `;
      setTimeout(() => form.submit(), 10);
    }
  });

  updateForecast();
}

/* ==========================================================================
   8. Predict Form Quick-Presets
   ========================================================================== */
function initPredictPresets() {
  const container = document.getElementById('predict-presets');
  if (!container) return;

  const presets = [
    { label: 'Sample: High Performer', sid: 'STU1050', name: 'Aarav Mehta', sec: '10-A', att: 95, assign: 92, prev: 90, hours: 5.0 },
    { label: 'Sample: Average Performer', sid: 'STU1051', name: 'Rohan Sharma', sec: '10-A', att: 72, assign: 68, prev: 65, hours: 2.5 },
    { label: 'Sample: At-Risk Performer', sid: 'STU1052', name: 'Kabir Singh', sec: '10-B', att: 38, assign: 35, prev: 32, hours: 0.5 }
  ];

  container.innerHTML = `
    <div class="preset-bar">
      <span class="hint" style="font-weight:500">Load sample</span>
      ${presets.map((p, idx) => `<button type="button" class="preset-chip" data-preset="${idx}">${p.label.replace('Sample: ', '')}</button>`).join('')}
    </div>
  `;

  container.querySelectorAll('[data-preset]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const p = presets[parseInt(btn.getAttribute('data-preset'), 10)];
      if (!p) return;

      const setVal = (id, val) => {
        const input = document.getElementById(id);
        if (input) {
          input.value = val;
          input.dispatchEvent(new Event('input', { bubbles: true }));
        }
      };

      setVal('student_id', p.sid);
      setVal('name', p.name);
      setVal('class_section', p.sec);
      setVal('attendance', p.att);
      setVal('assignment_score', p.assign);
      setVal('previous_grade', p.prev);
      setVal('study_hours', p.hours);
    });
  });
}

/* ==========================================================================
   9. CSV Drag-and-Drop & Instant Preview (Upload Page)
   ========================================================================== */
function initCsvDropzone() {
  const dropzone = document.getElementById('dropzone');
  const fileInput = document.getElementById('file');
  const previewContainer = document.getElementById('csv-preview-container');
  if (!dropzone || !fileInput) return;

  ['dragenter', 'dragover'].forEach((eventName) => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropzone.classList.add('dropzone-active');
    });
  });

  ['dragleave', 'drop'].forEach((eventName) => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropzone.classList.remove('dropzone-active');
    });
  });

  dropzone.addEventListener('drop', (e) => {
    const dt = e.dataTransfer;
    const files = dt.files;
    if (files && files.length) {
      fileInput.files = files;
      handleFileSelected(files[0]);
    }
  });

  fileInput.addEventListener('change', () => {
    if (fileInput.files && fileInput.files.length) {
      handleFileSelected(fileInput.files[0]);
    }
  });

  function handleFileSelected(file) {
    const fileInfo = document.getElementById('dropzone-file-info');
    if (fileInfo) {
      const sizeKb = (file.size / 1024).toFixed(1);
      fileInfo.innerHTML = `
        <div class="selected-file-badge">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"></polyline></svg>
          <span style="font-weight:600">${escapeHtml(file.name)}</span>
          <span class="hint">(${sizeKb} KB)</span>
          <span class="badge High" style="font-size:11px;margin-left:6px">Ready</span>
        </div>
      `;
    }

    if (!previewContainer) return;

    const reader = new FileReader();
    reader.onload = function(e) {
      const text = e.target.result;
      renderCsvPreview(text);
    };
    reader.readAsText(file.slice(0, 10240));
  }

  function renderCsvPreview(csvText) {
    const lines = csvText.trim().split(/\r\n|\n/).filter(line => line.trim().length > 0);
    if (!lines.length) return;

    const headers = parseCsvLine(lines[0]);
    const previewRows = lines.slice(1, 6).map(line => parseCsvLine(line));

    let html = `
      <div class="csv-preview-card">
        <div class="preview-header">
          <h3>File Preview <span class="hint">(first ${previewRows.length} rows)</span></h3>
        </div>
        <div class="table-wrap">
          <table class="preview-table">
            <thead>
              <tr>${headers.map(h => `<th>${escapeHtml(h)}</th>`).join('')}</tr>
            </thead>
            <tbody>
              ${previewRows.map(row => `
                <tr>${row.map(cell => `<td>${escapeHtml(cell)}</td>`).join('')}</tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
    previewContainer.innerHTML = html;
  }

  function parseCsvLine(line) {
    const result = [];
    let cur = '';
    let inQuotes = false;
    for (let i = 0; i < line.length; i++) {
      const char = line[i];
      if (char === '"') {
        inQuotes = !inQuotes;
      } else if (char === ',' && !inQuotes) {
        result.push(cur.trim());
        cur = '';
      } else {
        cur += char;
      }
    }
    result.push(cur.trim());
    return result;
  }
}

/* ==========================================================================
   10. Interactive Tables: Search & Click-to-Sort
   ========================================================================== */
function initTableFeatures() {
  initTableSearch();
  initTableSort();
}

function initTableSearch() {
  const searchInputs = document.querySelectorAll('[data-table-search]');
  searchInputs.forEach((input) => {
    const targetTableId = input.getAttribute('data-table-search');
    const table = document.getElementById(targetTableId);
    if (!table) return;

    const tbody = table.querySelector('tbody') || table;
    const rows = tbody.querySelectorAll('tr:not(:first-child)');

    input.addEventListener('input', () => {
      const query = input.value.toLowerCase().trim();
      let matchCount = 0;

      rows.forEach((row) => {
        if (row.querySelector('th')) return;

        const text = row.textContent.toLowerCase();
        const matches = text.includes(query);
        row.style.display = matches ? '' : 'none';
        if (matches) matchCount++;
      });

      let emptyMsg = table.parentNode.querySelector('.table-no-results');
      if (matchCount === 0 && query !== '') {
        if (!emptyMsg) {
          emptyMsg = document.createElement('div');
          emptyMsg.className = 'table-no-results empty';
          emptyMsg.textContent = 'No matching records found.';
          table.parentNode.appendChild(emptyMsg);
        }
        emptyMsg.style.display = 'block';
      } else if (emptyMsg) {
        emptyMsg.style.display = 'none';
      }
    });
  });
}

function initTableSort() {
  const sortableTables = document.querySelectorAll('table.sortable');
  sortableTables.forEach((table) => {
    const headers = table.querySelectorAll('th[data-sortable]');
    headers.forEach((th, colIdx) => {
      th.style.cursor = 'pointer';
      th.title = 'Click to sort';
      th.setAttribute('tabindex', '0');
      th.setAttribute('role', 'button');

      if (!th.querySelector('.sort-icon')) {
        const icon = document.createElement('span');
        icon.className = 'sort-icon';
        icon.innerHTML = ' &#x21c5;';
        th.appendChild(icon);
      }

      function handleSort() {
        const currentOrder = th.getAttribute('data-order') || 'desc';
        const newOrder = currentOrder === 'asc' ? 'desc' : 'asc';

        headers.forEach((otherTh) => {
          otherTh.removeAttribute('data-order');
          const otherIcon = otherTh.querySelector('.sort-icon');
          if (otherIcon) otherIcon.innerHTML = ' &#x21c5;';
        });

        th.setAttribute('data-order', newOrder);
        const icon = th.querySelector('.sort-icon');
        if (icon) {
          icon.innerHTML = newOrder === 'asc' ? ' &#x25b4;' : ' &#x25be;';
        }

        sortTable(table, colIdx, newOrder);
      }

      th.addEventListener('click', handleSort);
      th.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          handleSort();
        }
      });
    });
  });
}

function sortTable(table, colIdx, order) {
  const tbody = table.querySelector('tbody') || table;
  const rows = Array.from(tbody.querySelectorAll('tr')).filter(r => !r.querySelector('th'));

  rows.sort((a, b) => {
    const cellA = a.children[colIdx] ? a.children[colIdx].textContent.trim() : '';
    const cellB = b.children[colIdx] ? b.children[colIdx].textContent.trim() : '';

    const numA = parseFloat(cellA.replace(/[%$,]/g, ''));
    const numB = parseFloat(cellB.replace(/[%$,]/g, ''));

    if (!isNaN(numA) && !isNaN(numB)) {
      return order === 'asc' ? numA - numB : numB - numA;
    }

    return order === 'asc'
      ? cellA.localeCompare(cellB)
      : cellB.localeCompare(cellA);
  });

  rows.forEach(r => tbody.appendChild(r));
}

/* ==========================================================================
   11. Quick Fill Demo Login
   ========================================================================== */
function initQuickFillLogin() {
  const quickFillBtns = document.querySelectorAll('[data-login-user]');
  if (!quickFillBtns.length) return;

  quickFillBtns.forEach((btn) => {
    btn.addEventListener('click', () => {
      const usernameInput = document.getElementById('username');
      const passwordInput = document.getElementById('password');
      if (!usernameInput || !passwordInput) return;

      const user = btn.getAttribute('data-login-user');
      const pass = btn.getAttribute('data-login-pass');
      usernameInput.value = user;
      passwordInput.value = pass;

      usernameInput.classList.add('pulse-highlight');
      passwordInput.classList.add('pulse-highlight');
      setTimeout(() => {
        usernameInput.classList.remove('pulse-highlight');
        passwordInput.classList.remove('pulse-highlight');
      }, 500);
    });
  });
}

function initLoginForm() {
  const loginForm = document.querySelector('.login-card form');
  if (!loginForm) return;

  loginForm.addEventListener('submit', () => {
    const submitBtn = loginForm.querySelector('button[type="submit"]');
    if (submitBtn && !submitBtn.disabled) {
      submitBtn.disabled = true;
      submitBtn.classList.add('btn-loading');
      submitBtn.innerHTML = `
        <span class="spinner" aria-hidden="true"></span>
        <span>Logging in...</span>
      `;
    }
  });
}

function escapeHtml(str) {
  if (typeof str !== 'string') return str;
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}
