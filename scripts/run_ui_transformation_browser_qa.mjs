import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';

const APP_URL = process.env.VEYRA_APP_URL || 'http://127.0.0.1:8501';
const CDP_URL = process.env.VEYRA_CDP_URL || 'http://127.0.0.1:9222';
const OUT_DIR = path.resolve('reports/ui_transformation');
const SHOT_DIR = path.join(OUT_DIR, 'screenshots');
fs.mkdirSync(SHOT_DIR, { recursive: true });

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function httpGetJson(url) {
  return new Promise((resolve, reject) => {
    http
      .get(url, (res) => {
        let body = '';
        res.on('data', (chunk) => {
          body += chunk;
        });
        res.on('end', () => {
          try {
            resolve(JSON.parse(body));
          } catch (err) {
            reject(new Error(`Invalid JSON from ${url}: ${err.message}`));
          }
        });
      })
      .on('error', reject);
  });
}

class CdpClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.nextId = 1;
    this.pending = new Map();
    this.events = new Map();
    this.openPromise = new Promise((resolve, reject) => {
      this.ws.addEventListener('open', resolve, { once: true });
      this.ws.addEventListener('error', reject, { once: true });
    });
    this.ws.addEventListener('message', (event) => {
      const msg = JSON.parse(event.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) {
          reject(new Error(`CDP ${msg.error.code}: ${msg.error.message}`));
        } else {
          resolve(msg.result);
        }
      } else if (msg.method) {
        const listeners = this.events.get(msg.method) || [];
        for (const cb of listeners) {
          cb(msg.params);
        }
      }
    });
  }

  async connect() {
    await this.openPromise;
  }

  on(method, cb) {
    if (!this.events.has(method)) {
      this.events.set(method, []);
    }
    this.events.get(method).push(cb);
  }

  send(method, params = {}) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }

  close() {
    this.ws.close();
  }
}

async function evalExpr(cdp, expression) {
  const res = await cdp.send('Runtime.evaluate', {
    expression,
    awaitPromise: true,
    returnByValue: true,
  });
  if (res.exceptionDetails) {
    throw new Error(`JS error: ${JSON.stringify(res.exceptionDetails)}`);
  }
  return res.result?.value;
}

async function waitForCondition(cdp, description, fnExpr, timeoutMs = 30000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const ok = await evalExpr(cdp, fnExpr);
    if (ok) return true;
    await sleep(300);
  }
  const snippet = await evalExpr(cdp, '(document.querySelector("[data-testid=stMain]")?.innerText || document.body?.innerText || "").slice(0, 900)');
  throw new Error(`Timed out waiting for: ${description}\nVisible main text:\n${snippet}`);
}

async function waitForAppSettled(cdp, timeoutMs = 25000) {
  await waitForCondition(
    cdp,
    'Streamlit settled',
    `(() => {
      const running = document.querySelector('[data-testid="stStatusWidget"] [data-testid="stRunningIcon"]');
      const skeleton = document.querySelector('[data-testid="stSkeleton"]');
      const stopBtn = Array.from(document.querySelectorAll('button')).some((b) => (b.innerText || '').trim() === 'Stop');
      return !running && !skeleton && !stopBtn && document.body && document.body.innerText.includes('VEYRA');
    })()`,
    timeoutMs,
  );
  await sleep(500);
}

async function capturePng(cdp, filename, fullPage = false) {
  await evalExpr(
    cdp,
    `(() => {
      window.scrollTo(0, 0);
      for (const el of document.querySelectorAll('[data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stSidebar"], [data-testid="stSidebarContent"], [data-testid="stSidebarUserContent"]')) {
        el.scrollTop = 0;
        el.scrollLeft = 0;
      }
      // Reset any nested horizontally-scrolled container (scrollIntoView can leave the
      // sidebar shifted, which clips its labels in the captured PNG).
      const sb = document.querySelector('[data-testid="stSidebar"]');
      if (sb) {
        for (const el of sb.querySelectorAll('*')) {
          if (el.scrollLeft) el.scrollLeft = 0;
        }
      }
      // Streamlit persists the collapsed sidebar in localStorage; a previous mobile
      // viewport can leave desktop screenshots without navigation. Re-expand it.
      if (window.innerWidth > 900) {
        const box = sb ? sb.getBoundingClientRect() : null;
        if (!box || box.width < 80) {
          const expandBtn =
            document.querySelector('[data-testid="stExpandSidebarButton"] button') ||
            document.querySelector('[data-testid="stSidebarCollapsedControl"] button') ||
            document.querySelector('button[aria-label*="Open sidebar" i]');
          if (expandBtn) expandBtn.click();
        }
      }
    })()`,
  );
  await sleep(600);
  const shot = await cdp.send('Page.captureScreenshot', {
    format: 'png',
    captureBeyondViewport: fullPage,
  });
  const outPath = path.join(SHOT_DIR, filename);
  fs.writeFileSync(outPath, Buffer.from(shot.data, 'base64'));
  return outPath;
}

async function clickSidebarRoute(cdp, label) {
  await evalExpr(
    cdp,
    `(() => {
      const sb = document.querySelector('[data-testid="stSidebar"]');
      const expanded = sb && sb.getAttribute('aria-expanded') !== 'false' && sb.getBoundingClientRect().width > 20;
      if (!expanded) {
        const expandBtn =
          document.querySelector('[data-testid="stExpandSidebarButton"] button') ||
          document.querySelector('button[aria-label*="Open sidebar" i]') ||
          document.querySelector('[data-testid="collapsedControl"] button');
        if (expandBtn) expandBtn.click();
      }
    })()`,
  );
  await sleep(300);

  // Specialist workspaces are permanently visible in the sidebar, so no expander step is needed.
  const clicked = await evalExpr(
    cdp,
    `(() => {
      const sidebar = document.querySelector('[data-testid="stSidebar"]');
      if (!sidebar) return false;
      const labels = Array.from(sidebar.querySelectorAll('label'));
      for (const el of labels) {
        if ((el.innerText || '').trim().includes(${JSON.stringify(label)})) {
          el.scrollIntoView({ block: 'nearest', inline: 'nearest' });
          el.click();
          return true;
        }
      }
      return false;
    })()`,
  );
  if (!clicked) {
    throw new Error(`Sidebar route not found: ${label}`);
  }
  await waitForAppSettled(cdp);

  await evalExpr(
    cdp,
    `(() => {
      if (window.innerWidth <= 900) {
        const collapseBtn =
          document.querySelector('[data-testid="stSidebarCollapseButton"] button') ||
          document.querySelector('button[aria-label*="Close sidebar" i]');
        if (collapseBtn) collapseBtn.click();
      }
    })()`,
  );
  await sleep(250);
}

async function clickButtonMatching(cdp, substring) {
  const clicked = await evalExpr(
    cdp,
    `(() => {
      const buttons = Array.from(document.querySelectorAll('button'));
      for (const btn of buttons) {
        const txt = (btn.innerText || '').trim();
        if (txt.includes(${JSON.stringify(substring)})) {
          btn.scrollIntoView({ block: 'center' });
          btn.click();
          return txt;
        }
      }
      return null;
    })()`,
  );
  if (!clicked) {
    const visibleButtons = await evalExpr(
      cdp,
      'Array.from(document.querySelectorAll("button")).map(b => (b.innerText || "").trim()).filter(Boolean)',
    );
    throw new Error(`Button containing "${substring}" not found. Available: ${JSON.stringify(visibleButtons)}`);
  }
  await waitForAppSettled(cdp, 25000);
  return clicked;
}

async function clickRadioLabel(cdp, substring) {
  const clicked = await evalExpr(
    cdp,
    `(() => {
      const labels = Array.from(document.querySelectorAll('[data-testid="stRadio"] label'));
      for (const el of labels) {
        const txt = (el.innerText || '').trim();
        if (txt.includes(${JSON.stringify(substring)})) {
          el.scrollIntoView({ block: 'nearest', inline: 'nearest' });
          el.click();
          return txt;
        }
      }
      return null;
    })()`,
  );
  if (!clicked) {
    const allLabels = await evalExpr(
      cdp,
      'Array.from(document.querySelectorAll("[data-testid=stRadio] label")).map(l => (l.innerText || "").trim())',
    );
    throw new Error(`Radio option "${substring}" not found. Available: ${JSON.stringify(allLabels)}`);
  }
  await waitForAppSettled(cdp, 25000);
  return clicked;
}

async function selectStreamlitOption(cdp, labelSubstring, optionSubstring) {
  const opened = await evalExpr(
    cdp,
    `(() => {
      const main = document.querySelector('[data-testid="stMain"]') || document;
      const boxes = Array.from(main.querySelectorAll('[data-testid="stSelectbox"]'));
      const box = boxes.find((b) => (b.innerText || '').includes(${JSON.stringify(labelSubstring)}));
      if (!box) {
        return { ok: false, available: boxes.map((b) => (b.innerText || '').trim()) };
      }
      const clickTarget =
        box.querySelector('div[data-baseweb="select"] > div') ||
        box.querySelector('[role="combobox"]') ||
        box.querySelector('[data-baseweb="select"]');
      if (!clickTarget) return { ok: false, available: ['no clickTarget inside matching box'] };
      clickTarget.scrollIntoView({ block: 'center' });
      clickTarget.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true }));
      clickTarget.click();
      const inp = box.querySelector('input');
      if (inp) inp.focus();
      return { ok: true };
    })()`,
  );
  if (!opened?.ok) {
    throw new Error(`Selectbox "${labelSubstring}" not found. Available: ${JSON.stringify(opened?.available)}`);
  }
  await sleep(350);

  // Ensure menu opened via ArrowDown if BaseWeb did not open on synthetic click
  const hasMenu = await evalExpr(
    cdp,
    `document.querySelectorAll('[data-baseweb="menu"] li, ul[role="listbox"] li, [role="option"]').length > 0`,
  );
  if (!hasMenu) {
    await cdp.send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'ArrowDown', code: 'ArrowDown' });
    await cdp.send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'ArrowDown', code: 'ArrowDown' });
    await sleep(300);
  }

  for (let i = 0; i < 18; i++) {
    const matched = await evalExpr(
      cdp,
      `(() => {
        const opts = Array.from(document.querySelectorAll('[data-baseweb="menu"] li, ul[role="listbox"] li, [role="option"]'));
        for (const opt of opts) {
          const txt = (opt.innerText || '').trim();
          if (txt.includes(${JSON.stringify(optionSubstring)})) {
            opt.click();
            return txt;
          }
        }
        return null;
      })()`,
    );
    if (matched) {
      await waitForAppSettled(cdp);
      return matched;
    }
    await cdp.send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'ArrowDown', code: 'ArrowDown' });
    await cdp.send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'ArrowDown', code: 'ArrowDown' });
    await sleep(90);
  }
  const seenOpts = await evalExpr(
    cdp,
    `Array.from(document.querySelectorAll('[data-baseweb="menu"] li, ul[role="listbox"] li, [role="option"]')).map((o) => (o.innerText || '').trim())`,
  );
  throw new Error(`Selectbox "${labelSubstring}" option "${optionSubstring}" not found. Seen options: ${JSON.stringify(seenOpts)}`);
}

async function collectLayoutMetrics(cdp, viewport) {
  return evalExpr(
    cdp,
    `(() => {
      const vw = window.innerWidth;
      const docOverflow = document.documentElement.scrollWidth > vw + 2;
      const bodyStyle = getComputedStyle(document.body);
      const appStyle = getComputedStyle(document.querySelector('.stApp') || document.body);
      const bgColor = appStyle.backgroundColor || bodyStyle.backgroundColor;

      const header = document.querySelector('header[data-testid="stHeader"]');
      const mainBlock = document.querySelector('[data-testid="stMainBlockContainer"]');
      const firstHero = document.querySelector('.veyra-surface, h1');
      let headerOverlap = false;
      if (header && firstHero) {
        const hr = header.getBoundingClientRect();
        const mr = firstHero.getBoundingClientRect();
        headerOverlap = mr.top < hr.bottom - 4 && hr.height > 10;
      } else if (header && mainBlock) {
        const hr = header.getBoundingClientRect();
        const padTop = parseFloat(getComputedStyle(mainBlock).paddingTop || '0');
        const mr = mainBlock.getBoundingClientRect();
        headerOverlap = mr.top + padTop < hr.bottom - 4 && hr.height > 10;
      }

      const kpiIssues = [];
      for (const card of document.querySelectorAll('.veyra-kpi-card')) {
        const r = card.getBoundingClientRect();
        if (r.right > vw + 2 || card.scrollWidth > card.clientWidth + 4) {
          kpiIssues.push((card.innerText || '').slice(0, 60));
        }
      }

      const buttonIssues = [];
      for (const btn of document.querySelectorAll('button')) {
        const r = btn.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) continue;
        if (r.right > vw + 2) {
          buttonIssues.push((btn.innerText || '').slice(0, 40));
        }
      }

      const plotlyIssues = [];
      for (const plot of document.querySelectorAll('.js-plotly-plot')) {
        const r = plot.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) continue;
        if (r.right > vw + 4) {
          plotlyIssues.push({ width: r.width, right: r.right, vw });
        }
      }

      const tableIssues = [];
      for (const tbl of document.querySelectorAll('[data-testid="stDataFrame"], table')) {
        const r = tbl.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) continue;
        if (r.right > vw + 4) {
          tableIssues.push({ width: r.width, right: r.right, vw });
        }
      }

      return {
        viewport: ${JSON.stringify(viewport.name)},
        innerWidth: vw,
        scrollWidth: document.documentElement.scrollWidth,
        bgColor,
        docOverflow,
        headerOverlap,
        kpiIssues,
        buttonIssues,
        plotlyIssues,
        tableIssues,
      };
    })()`,
  );
}

async function main() {
  const targets = await httpGetJson(`${CDP_URL}/json/list`);
  const pageTarget = targets.find((t) => t.type === 'page') || targets[0];
  if (!pageTarget?.webSocketDebuggerUrl) {
    throw new Error(`No CDP page target found at ${CDP_URL}`);
  }

  const cdp = new CdpClient(pageTarget.webSocketDebuggerUrl);
  await cdp.connect();

  const consoleErrors = [];
  const pageErrors = [];
  const failedRequests = [];

  cdp.on('Runtime.consoleAPICalled', (p) => {
    if (p.type === 'error') {
      consoleErrors.push(p.args.map((a) => a.value ?? a.description ?? '').join(' '));
    }
  });
  cdp.on('Runtime.exceptionThrown', (p) => {
    pageErrors.push(p.exceptionDetails?.text || JSON.stringify(p.exceptionDetails));
  });
  cdp.on('Network.loadingFailed', (p) => {
    if (!p.canceled) {
      failedRequests.push({ errorText: p.errorText, type: p.type });
    }
  });

  await cdp.send('Page.enable');
  await cdp.send('Runtime.enable');
  await cdp.send('Network.enable');
  await cdp.send('Emulation.setDeviceMetricsOverride', {
    width: 1600,
    height: 1000,
    deviceScaleFactor: 1,
    mobile: false,
  });

  await cdp.send('Page.navigate', { url: APP_URL });
  await waitForCondition(
    cdp,
    'Initial Overview ready',
    `(() => {
      const txt = document.body?.innerText || '';
      return txt.includes('EVIDENCE-GATED MULTISENSOR INTELLIGENCE') && txt.includes('How VEYRA works');
    })()`,
    35000,
  );
  await waitForAppSettled(cdp);

  const checks = [];
  const record = (name, ok, detail) => {
    checks.push({ name, ok, detail });
    if (!ok) {
      throw new Error(`Check failed [${name}]: ${detail}`);
    }
  };

  // 1. Overview initial + dark theme check
  await sleep(700);
  const overviewMetrics = await collectLayoutMetrics(cdp, { name: '1600x1000' });
  record(
    'overview_dark_theme',
    overviewMetrics.bgColor === 'rgb(11, 16, 27)',
    `bgColor=${overviewMetrics.bgColor}`,
  );
  await capturePng(cdp, '01_overview_initial.png');

  // 2. Begin Analysis -> Stage UCI Sample Dataset & run RA-EGCR analysis -> Results & Explanation
  await clickButtonMatching(cdp, 'Begin Analysis');
  await waitForCondition(
    cdp,
    'Analyze 4-step view loaded',
    `(() => (document.querySelector('[data-testid="stMain"]')?.innerText || '').includes('1. Select dataset'))()`,
  );
  await clickButtonMatching(cdp, 'Load UCI Sample Dataset');
  await clickButtonMatching(cdp, 'RUN INTELLIGENT ANALYSIS');
  await waitForCondition(
    cdp,
    'Analyze completed',
    `(() => {
      const txt = document.querySelector('[data-testid="stMain"]')?.innerText || '';
      return txt.includes('COMPLETED') && txt.includes('4. Inspect results');
    })()`,
    45000,
  );
  await capturePng(cdp, '05_analyze_completed.png');
  await clickSidebarRoute(cdp, 'Results & Explanation');
  await waitForCondition(
    cdp,
    'Results & Explanation loaded',
    `(() => {
      const txt = document.querySelector('[data-testid="stMain"]')?.innerText || '';
      return txt.includes('Sensor-Level Results Table') && txt.includes('EvidenceGate');
    })()`,
  );
  await capturePng(cdp, '05b_results_explanation.png');
  record('analyze_and_results_completed_run', true, 'Analyze 4-step workflow executes RA-EGCR and Results & Explanation displays sensor table & provenance');

  // 3. Cross-workspace jump from Results & Explanation to Sensor Intelligence
  await clickButtonMatching(cdp, 'Sensor Intelligence');
  await waitForCondition(
    cdp,
    'Sensor Intelligence loaded',
    `(() => {
      const txt = document.querySelector('[data-testid="stMain"]')?.innerText || '';
      return txt.includes('Grouped 14-Physical-Sensor') || txt.includes('10-Point');
    })()`,
  );
  await selectStreamlitOption(cdp, 'Filter by modality group', 'Pressure');
  await waitForCondition(
    cdp,
    'Modality filter Pressure',
    `(() => {
      const txt = document.querySelector('[data-testid="stMain"]')?.innerText || '';
      return txt.includes('Pressure (PS1–PS6)') && txt.includes('PS1');
    })()`,
  );
  await selectStreamlitOption(cdp, 'Filter by modality group', 'All Modalities');
  await waitForCondition(
    cdp,
    '10-Point Inspection visible',
    `(() => (document.querySelector('[data-testid="stMain"]')?.innerText || '').includes('10-Point'))()`,
  );
  await capturePng(cdp, '02_sensor_intelligence.png');
  record('sensor_intelligence_modality_and_inspection', true, 'Overview jump -> Grouped 14-sensor matrix + Pressure filter + 10-point inspection');

  // 4. Recovery Studio STEP A-E + Completed run
  await clickSidebarRoute(cdp, 'Recovery Studio');
  await waitForCondition(
    cdp,
    'Recovery Studio STEP A-E',
    `(() => {
      const txt = document.querySelector('[data-testid="stMain"]')?.innerText || '';
      return txt.includes('STEP A') && txt.includes('STEP B') && txt.includes('STEP C');
    })()`,
  );
  await clickRadioLabel(cdp, 'Deterministic 3-Min Demo');
  await waitForAppSettled(cdp, 30000);
  await waitForCondition(
    cdp,
    'Recovery Studio Completed state',
    `(() => {
      const txt = document.querySelector('[data-testid="stMain"]')?.innerText || '';
      const stopBtn = Array.from(document.querySelectorAll('button')).some((b) => (b.innerText || '').trim() === 'Stop');
      return !stopBtn && txt.includes('COMPLETED') && txt.includes('STEP D') && txt.includes('STEP E');
    })()`,
    45000,
  );
  await clickButtonMatching(cdp, 'Next Step');
  await waitForAppSettled(cdp, 25000);
  await clickButtonMatching(cdp, 'Next Step');
  await waitForAppSettled(cdp, 25000);
  await waitForCondition(
    cdp,
    'Recovery Studio Step 3 Completed state',
    `(() => {
      const txt = document.querySelector('[data-testid="stMain"]')?.innerText || '';
      const stopBtn = Array.from(document.querySelectorAll('button')).some((b) => (b.innerText || '').trim() === 'Stop');
      return !stopBtn && txt.includes('COMPLETED') && txt.includes('Step 3');
    })()`,
    45000,
  );
  await capturePng(cdp, '03_recovery_studio_completed.png');
  record('recovery_studio_completed', true, 'Recovery Studio Deterministic 3-min demo Step 3 completed STEP A-E');

  // 5. Severe Multi-Sensor Outage -> EvidenceGate REJECT
  await clickRadioLabel(cdp, 'Severe Multi-Sensor Outage');
  await evalExpr(
    cdp,
    `(() => {
      const main = document.querySelector('[data-testid="stMain"]') || document;
      const btns = Array.from(main.querySelectorAll('button'));
      const runBtn = btns.find((b) => /run|execute|apply/i.test((b.innerText || '').trim()));
      if (runBtn) {
        runBtn.scrollIntoView({ block: 'center' });
        runBtn.click();
        return runBtn.innerText;
      }
      return null;
    })()`,
  );
  await waitForAppSettled(cdp, 25000);
  await waitForCondition(
    cdp,
    'EvidenceGate REJECT triggered',
    `(() => {
      const txt = document.querySelector('[data-testid="stMain"]')?.innerText || '';
      return txt.includes('EVIDENCE GATE: REJECT') && txt.includes('REJECTED');
    })()`,
    45000,
  );
  await capturePng(cdp, '04_recovery_studio_rejected.png');
  record('recovery_studio_evidence_gate_reject', true, 'Severe Multi-Sensor Outage triggered EVIDENCE GATE: REJECT & STATE: REJECTED');

  // 6. Return to Deterministic Demo so system finishes in clean Completed state
  await clickRadioLabel(cdp, 'Deterministic 3-Min Demo');
  await waitForCondition(
    cdp,
    'Recovery Studio restored Completed',
    `(() => (document.querySelector('[data-testid="stMain"]')?.innerText || '').includes('COMPLETED'))()`,
    45000,
  );

  // 7. Model Validation Ground-Truth Distinction
  await clickSidebarRoute(cdp, 'Model Validation');
  await waitForCondition(
    cdp,
    'Model Validation 4-row matrix',
    `(() => {
      const txt = document.querySelector('[data-testid="stMain"]')?.innerText || '';
      return txt.includes('Ground-Truth & Validation Data Distinction') && txt.includes('UNAVAILABLE') && txt.includes('0.0246') && txt.includes('Held-Out Test Benchmark');
    })()`,
  );
  await capturePng(cdp, '06_model_validation.png');
  record('model_validation_ground_truth_distinction', true, '4-row ground-truth distinction + UNAVAILABLE + held-out MAE 0.0246');

  // 8. Evidence Audit Provenance Ledger + Exports
  await clickSidebarRoute(cdp, 'Evidence Audit');
  await waitForCondition(
    cdp,
    'Evidence & Audit ledger',
    `(() => {
      const txt = document.querySelector('[data-testid="stMain"]')?.innerText || '';
      return (
        txt.includes('Provenance Ledger') &&
        txt.includes('End-to-End Decision Timeline') &&
        txt.includes('Export Freshness-Guarded Audit Artifacts') &&
        txt.includes('OBSERVED') &&
        txt.includes('RECONSTRUCTED')
      );
    })()`,
  );
  const downloadBtnCount = await evalExpr(
    cdp,
    `Array.from(document.querySelectorAll('[data-testid="stMain"] button')).filter((b) => {
      const t = (b.innerText || '').trim();
      return t.includes('(JSON)') || t.includes('(CSV)');
    }).length`,
  );
  record('evidence_audit_ledger_and_exports', downloadBtnCount >= 4, `downloadButtons=${downloadBtnCount}`);
  await capturePng(cdp, '07_evidence_audit.png');

  // 9. Multi-viewport responsive check
  const viewports = [
    { name: '1920x1080', width: 1920, height: 1080, mobile: false },
    { name: '1440x900', width: 1440, height: 900, mobile: false },
    { name: '1366x768', width: 1366, height: 768, mobile: false },
    { name: '1024x768', width: 1024, height: 768, mobile: false },
    { name: '768x1024', width: 768, height: 1024, mobile: true },
    { name: '390x844', width: 390, height: 844, mobile: true },
  ];
  const responsiveResults = [];

  for (const vp of viewports) {
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: vp.width,
      height: vp.height,
      deviceScaleFactor: 1,
      mobile: vp.mobile,
    });
    for (const route of ['Overview', 'Analyze', 'Results & Explanation', 'Recovery Studio']) {
      await clickSidebarRoute(cdp, route);
      await sleep(350);
      const m = await collectLayoutMetrics(cdp, vp);
      responsiveResults.push({ route, ...m });
      if (m.docOverflow || m.headerOverlap || m.kpiIssues.length || m.buttonIssues.length || m.plotlyIssues.length) {
        throw new Error(`Responsive issue on ${route} @ ${vp.name}: ${JSON.stringify(m)}`);
      }
      if ((vp.name === '768x1024' || vp.name === '390x844') && route === 'Overview') {
        await capturePng(cdp, `08_responsive_${vp.name}_overview.png`, false);
      }
      if (vp.name === '390x844' && route === 'Recovery Studio') {
        await capturePng(cdp, '09_responsive_390x844_recovery.png', false);
      }
    }
  }

  record('runtime_console_errors_zero', consoleErrors.length === 0, `consoleErrors=${JSON.stringify(consoleErrors)}`);
  record('runtime_page_errors_zero', pageErrors.length === 0, `pageErrors=${JSON.stringify(pageErrors)}`);
  record('runtime_network_failures_zero', failedRequests.length === 0, `failedRequests=${JSON.stringify(failedRequests)}`);

  const report = {
    timestamp: new Date().toISOString(),
    appUrl: APP_URL,
    totalChecks: checks.length,
    passedChecks: checks.filter((c) => c.ok).length,
    checks,
    responsiveResults,
    consoleErrors,
    pageErrors,
    failedRequests,
  };
  const reportPath = path.join(OUT_DIR, 'browser_qa_report.json');
  fs.writeFileSync(reportPath, JSON.stringify(report, null, 2));
  console.log(`BROWSER QA PASSED: ${report.passedChecks}/${report.totalChecks} checks across ${viewports.length} viewports -> ${reportPath}`);
  cdp.close();
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
