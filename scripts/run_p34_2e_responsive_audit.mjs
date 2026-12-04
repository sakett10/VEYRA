import fs from 'node:fs';
import path from 'node:path';

const CDP_URL = 'http://127.0.0.1:9222';
const APP_URL = 'http://127.0.0.1:8501';
const SHOT_DIR = path.resolve('reports/p34_2/screenshots/responsive');
const REPORT_JSON = path.resolve('reports/p34_2/responsive_ui_metrics.json');

fs.mkdirSync(SHOT_DIR, { recursive: true });

class CdpClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.nextId = 1;
    this.pending = new Map();
    this.events = [];
  }

  async connect() {
    await new Promise((resolve, reject) => {
      this.ws.addEventListener('open', resolve, { once: true });
      this.ws.addEventListener('error', reject, { once: true });
    });
    this.ws.addEventListener('message', (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(JSON.stringify(msg.error)));
        else resolve(msg.result);
      } else if (msg.method) {
        this.events.push(msg);
      }
    });
  }

  send(method, params = {}, sessionId = undefined) {
    const id = this.nextId++;
    const payload = { id, method, params };
    if (sessionId) payload.sessionId = sessionId;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify(payload));
    });
  }

  close() {
    this.ws.close();
  }
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function evalJs(cdp, sid, expression) {
  const res = await cdp.send(
    'Runtime.evaluate',
    { expression, returnByValue: true, awaitPromise: true },
    sid,
  );
  if (res?.exceptionDetails) {
    throw new Error(`JS eval error: ${JSON.stringify(res.exceptionDetails)}`);
  }
  return res?.result?.value;
}

async function waitForText(cdp, sid, text, timeoutMs = 60000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const found = await evalJs(
      cdp,
      sid,
      `document.body && document.body.innerText.includes(${JSON.stringify(text)})`,
    );
    if (found) return true;
    await sleep(350);
  }
  return false;
}

async function waitForIdle(cdp, sid, timeoutMs = 45000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const running = await evalJs(
      cdp,
      sid,
      `Boolean(document.querySelector('[data-testid="stStatusWidget"]'))`,
    );
    if (!running) {
      await sleep(350);
      return true;
    }
    await sleep(300);
  }
  return false;
}

async function clickButtonByText(cdp, sid, label) {
  return Boolean(
    await evalJs(
      cdp,
      sid,
      `(() => {
        const btns = Array.from(document.querySelectorAll('button'));
        const b = btns.find(x => (x.innerText || '').trim().includes(${JSON.stringify(label)}));
        if (!b || b.disabled) return false;
        b.scrollIntoView({ block: 'center' });
        b.click();
        return true;
      })()`,
    ),
  );
}

async function ensureSidebarOpen(cdp, sid) {
  await evalJs(
    cdp,
    sid,
    `(() => {
      const sb = document.querySelector('[data-testid="stSidebar"]');
      if (sb && sb.getAttribute('aria-expanded') === 'true') return true;
      const btn = document.querySelector('[data-testid="stExpandSidebarButton"], [data-testid="collapsedControl"] button, button[aria-label*="sidebar" i]');
      if (btn) { btn.click(); return true; }
      return false;
    })()`,
  );
  await sleep(400);
}

async function clickSidebarNav(cdp, sid, label) {
  await ensureSidebarOpen(cdp, sid);
  const clicked = await evalJs(
    cdp,
    sid,
    `(() => {
      const sb = document.querySelector('[data-testid="stSidebar"]');
      if (!sb) return false;
      const els = Array.from(sb.querySelectorAll('label, p, span'));
      const target = els.find(x => (x.innerText || '').trim() === ${JSON.stringify(label)});
      if (!target) return false;
      target.click();
      return true;
    })()`,
  );
  await sleep(500);
  return Boolean(clicked);
}

async function scrollMainTo(cdp, sid, y) {
  return await evalJs(
    cdp,
    sid,
    `(() => {
      const candidates = [
        document.querySelector('[data-testid="stMain"]'),
        document.querySelector('[data-testid="stAppViewContainer"]'),
        document.querySelector('section.main'),
        document.scrollingElement,
      ].filter(Boolean);
      for (const el of candidates) {
        if (el.scrollHeight > el.clientHeight + 5) {
          el.scrollTop = ${y};
          return { tag: el.tagName, testid: el.getAttribute('data-testid') || '', scrollTop: el.scrollTop, scrollHeight: el.scrollHeight, clientHeight: el.clientHeight };
        }
      }
      window.scrollTo(0, ${y});
      return { tag: 'window', testid: '', scrollTop: window.scrollY, scrollHeight: document.documentElement.scrollHeight, clientHeight: window.innerHeight };
    })()`,
  );
}

async function setViewport(cdp, sid, width, height) {
  await cdp.send(
    'Emulation.setDeviceMetricsOverride',
    { width, height, deviceScaleFactor: 1, mobile: width < 768 },
    sid,
  );
  await sleep(600);
}

async function inspectLayout(cdp, sid, viewportW, viewportH) {
  return await evalJs(
    cdp,
    sid,
    `(() => {
      const main = document.querySelector('[data-testid="stMain"]') || document.querySelector('section.main') || document.body;
      const header = document.querySelector('header[data-testid="stHeader"]');
      const headerBottom = header ? header.getBoundingClientRect().bottom : 0;
      const docOverflow = document.documentElement.scrollWidth > window.innerWidth + 2;
      const mainRect = main.getBoundingClientRect();

      // Check top-most heading or hero inside main for header overlap / clipping
      const block = main.querySelector('.block-container') || main;
      const topEls = Array.from(block.querySelectorAll('h1, h2, h3, .veyra-kicker, .veyra-surface'))
        .filter(el => {
          const r = el.getBoundingClientRect();
          return r.width > 0 && r.height > 0;
        });
      const firstTopEl = topEls[0] || null;
      const firstTopRect = firstTopEl ? firstTopEl.getBoundingClientRect() : null;
      const headerOverlap = firstTopRect ? firstTopRect.top < Math.max(headerBottom - 4, 0) : false;

      // Check all VEYRA KPI cards and labels/values
      const kpiIssues = [];
      const kpiCards = Array.from(main.querySelectorAll('[data-veyra-kpi="true"], .veyra-kpi-card'));
      for (const card of kpiCards) {
        const r = card.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) continue;
        if (r.right > window.innerWidth + 2) {
          kpiIssues.push({ kind: 'card_overflow_viewport', text: card.innerText.slice(0, 60), right: Math.round(r.right), vw: window.innerWidth });
        }
        const parts = card.querySelectorAll('.veyra-kpi-label, .veyra-kpi-value, .veyra-kpi-sub');
        for (const p of parts) {
          if (p.scrollWidth > p.clientWidth + 2) {
            kpiIssues.push({ kind: 'kpi_text_overflow', cls: p.className, text: p.innerText.slice(0, 60), scrollW: p.scrollWidth, clientW: p.clientWidth });
          }
        }
      }

      // Check any remaining stMetric elements
      const stMetricIssues = [];
      for (const m of Array.from(main.querySelectorAll('[data-testid="stMetric"]'))) {
        const parts = m.querySelectorAll('[data-testid="stMetricLabel"], [data-testid="stMetricValue"]');
        for (const p of parts) {
          if (p.scrollWidth > p.clientWidth + 2) {
            stMetricIssues.push({ text: p.innerText.slice(0, 60), scrollW: p.scrollWidth, clientW: p.clientWidth });
          }
        }
      }

      // Check visible buttons inside main
      const buttonIssues = [];
      const buttons = Array.from(main.querySelectorAll('button')).filter(b => {
        const r = b.getBoundingClientRect();
        return r.width > 0 && r.height > 0 && (b.innerText || '').trim().length > 0;
      });
      for (const b of buttons) {
        const r = b.getBoundingClientRect();
        if (b.scrollWidth > b.clientWidth + 3) {
          buttonIssues.push({ kind: 'btn_horizontal_clip', text: b.innerText.trim().slice(0, 60), scrollW: b.scrollWidth, clientW: b.clientWidth });
        }
        if (b.scrollHeight > b.clientHeight + 3) {
          buttonIssues.push({ kind: 'btn_vertical_clip', text: b.innerText.trim().slice(0, 60), scrollH: b.scrollHeight, clientH: b.clientHeight });
        }
        if (r.right > window.innerWidth + 2) {
          buttonIssues.push({ kind: 'btn_outside_viewport', text: b.innerText.trim().slice(0, 60), right: Math.round(r.right), vw: window.innerWidth });
        }
      }

      // Check Plotly SVG legend vs title overlap if chart exists
      const plotlyIssues = [];
      for (const plot of Array.from(main.querySelectorAll('.js-plotly-plot'))) {
        const title = plot.querySelector('.gtitle');
        const legend = plot.querySelector('.legend');
        if (title && legend) {
          const tr = title.getBoundingClientRect();
          const lr = legend.getBoundingClientRect();
          const overlaps = !(lr.right < tr.left || lr.left > tr.right || lr.bottom < tr.top || lr.top > tr.bottom);
          if (overlaps) {
            plotlyIssues.push({ kind: 'legend_overlaps_title', title: title.textContent, titleRect: { top: Math.round(tr.top), bottom: Math.round(tr.bottom) }, legendRect: { top: Math.round(lr.top), bottom: Math.round(lr.bottom) } });
          }
        }
      }

      return {
        viewport: { width: window.innerWidth, height: window.innerHeight },
        mainWidth: Math.round(mainRect.width),
        headerBottom: Math.round(headerBottom),
        firstContentTop: firstTopRect ? Math.round(firstTopRect.top) : null,
        headerOverlap,
        docOverflow,
        docScrollWidth: document.documentElement.scrollWidth,
        kpiCardCount: kpiCards.length,
        kpiIssues,
        stMetricIssues,
        buttonCount: buttons.length,
        buttonIssues,
        plotlyIssues,
      };
    })()`,
  );
}

async function saveShot(cdp, sid, filename) {
  await sleep(450);
  const { data } = await cdp.send('Page.captureScreenshot', { format: 'png', fromSurface: true }, sid);
  fs.writeFileSync(path.join(SHOT_DIR, filename), Buffer.from(data, 'base64'));
  return filename;
}

async function main() {
  const ver = await (await fetch(`${CDP_URL}/json/version`)).json();
  const cdp = new CdpClient(ver.webSocketDebuggerUrl);
  await cdp.connect();

  const { targetId } = await cdp.send('Target.createTarget', { url: 'about:blank' });
  const { sessionId: sid } = await cdp.send('Target.attachToTarget', { targetId, flatten: true });
  await cdp.send('Page.enable', {}, sid);
  await cdp.send('Runtime.enable', {}, sid);
  await cdp.send('DOM.enable', {}, sid);

  await setViewport(cdp, sid, 1366, 768);
  await cdp.send('Page.navigate', { url: APP_URL }, sid);
  const loaded = await waitForText(cdp, sid, 'Multisensor intelligence, backed by evidence.', 60000);
  if (!loaded) throw new Error('Timed out waiting for VEYRA Workspace.');
  await waitForIdle(cdp, sid);

  // Load UCI sample & run analysis so Analysis results is populated
  const sampleClicked = await clickButtonByText(cdp, sid, 'Load UCI Sample Dataset');
  if (!sampleClicked) throw new Error('Failed to click Load UCI Sample Dataset.');
  const sampleReady = await waitForText(cdp, sid, 'Held-out UCI Hydraulic cycle', 30000);
  if (!sampleReady) throw new Error('Sample dataset did not load.');
  await waitForIdle(cdp, sid);

  const runClicked = await clickButtonByText(cdp, sid, 'Validate and Analyse Dataset');
  if (!runClicked) throw new Error('Failed to click Validate and Analyse Dataset.');
  const analysisReady = await waitForText(cdp, sid, 'Analysis ID:', 60000);
  if (!analysisReady) {
    const bodyText = await evalJs(cdp, sid, 'document.body.innerText');
    await saveShot(cdp, sid, 'debug_analysis_timeout.png');
    throw new Error(`Analysis did not complete. Body snippet: ${String(bodyText).slice(0, 1500)}`);
  }
  await waitForIdle(cdp, sid);

  const checks = [];
  const viewportsAll = [
    [1600, 1000],
    [1366, 768],
    [1024, 768],
    [768, 1024],
    [390, 844],
  ];

  // 1. Analysis results across all 5 viewports
  await clickSidebarNav(cdp, sid, 'Analysis results');
  await waitForText(cdp, sid, 'Result Validity & Evidence Sufficiency', 20000);
  await waitForIdle(cdp, sid);
  for (const [w, h] of viewportsAll) {
    await setViewport(cdp, sid, w, h);
    await scrollMainTo(cdp, sid, 0);
    const metrics = await inspectLayout(cdp, sid, w, h);
    const shot = await saveShot(cdp, sid, `analysis_${w}x${h}.png`);
    checks.push({ page: 'Analysis results', viewport: `${w}x${h}`, screenshot: shot, ...metrics });
  }

  // 2. Workspace across desktop, tablet, mobile
  await setViewport(cdp, sid, 1366, 768);
  await clickSidebarNav(cdp, sid, 'Workspace');
  await waitForText(cdp, sid, 'Multisensor intelligence, backed by evidence.', 20000);
  await waitForIdle(cdp, sid);
  for (const [w, h] of [[1366, 768], [768, 1024], [390, 844]]) {
    await setViewport(cdp, sid, w, h);
    await scrollMainTo(cdp, sid, 0);
    const metrics = await inspectLayout(cdp, sid, w, h);
    const shot = await saveShot(cdp, sid, `workspace_${w}x${h}.png`);
    checks.push({ page: 'Workspace', viewport: `${w}x${h}`, screenshot: shot, ...metrics });
  }

  // 3. Model validation across desktop, tablet, mobile
  await setViewport(cdp, sid, 1366, 768);
  await clickSidebarNav(cdp, sid, 'Model validation');
  await waitForText(cdp, sid, 'Model Validation & Scientific Benchmarks', 20000);
  await waitForIdle(cdp, sid);
  for (const [w, h] of [[1366, 768], [768, 1024], [390, 844]]) {
    await setViewport(cdp, sid, w, h);
    await scrollMainTo(cdp, sid, 0);
    const metrics = await inspectLayout(cdp, sid, w, h);
    const shot = await saveShot(cdp, sid, `validation_${w}x${h}.png`);
    checks.push({ page: 'Model validation', viewport: `${w}x${h}`, screenshot: shot, ...metrics });
  }

  // 4. Demonstration lab across desktop & tablet
  await setViewport(cdp, sid, 1366, 768);
  await clickSidebarNav(cdp, sid, 'Demonstration lab');
  await waitForText(cdp, sid, 'SYNTHETIC FAULT INJECTION DEMONSTRATION', 20000);
  await waitForIdle(cdp, sid);
  for (const [w, h] of [[1366, 768], [768, 1024]]) {
    await setViewport(cdp, sid, w, h);
    await scrollMainTo(cdp, sid, 0);
    const metrics = await inspectLayout(cdp, sid, w, h);
    const shot = await saveShot(cdp, sid, `demo_${w}x${h}.png`);
    checks.push({ page: 'Demonstration lab', viewport: `${w}x${h}`, screenshot: shot, ...metrics });
  }

  const consoleErrors = cdp.events
    .filter((e) => e.method === 'Runtime.consoleAPICalled' && e.params?.type === 'error')
    .map((e) => e.params.args?.map((a) => a.value || a.description).join(' '));
  const exceptions = cdp.events
    .filter((e) => e.method === 'Runtime.exceptionThrown')
    .map((e) => e.params?.exceptionDetails?.text || 'Exception');

  const failingChecks = checks.filter(
    (c) =>
      c.docOverflow ||
      c.headerOverlap ||
      c.kpiIssues.length > 0 ||
      c.stMetricIssues.length > 0 ||
      c.buttonIssues.length > 0 ||
      c.plotlyIssues.length > 0,
  );

  const report = {
    status: failingChecks.length === 0 && consoleErrors.length === 0 && exceptions.length === 0 ? 'PASS' : 'FAIL',
    checks_run: checks.length,
    failing_checks_count: failingChecks.length,
    console_errors: consoleErrors,
    uncaught_exceptions: exceptions,
    checks,
  };
  fs.writeFileSync(REPORT_JSON, JSON.stringify(report, null, 2), 'utf-8');
  console.log(JSON.stringify(report, null, 2));
  cdp.close();
  if (report.status !== 'PASS') process.exit(2);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});

