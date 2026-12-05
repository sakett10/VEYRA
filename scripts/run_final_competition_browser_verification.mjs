import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const CDP_URL = 'http://127.0.0.1:9222';
const APP_URL = 'http://127.0.0.1:8501';
const SHOT_DIR = path.resolve('reports/final_audit/screenshots');
const REPORT_JSON = path.resolve('reports/final_audit/browser_verification_report.json');
const PS5_PATH = path.resolve('data/raw/uci_hydraulic_447/extracted/PS5.txt');

const TMP_BASE = path.join(os.tmpdir(), 'veyra_final_competition_browser_verification');
const FIXTURE_DIR = path.join(TMP_BASE, 'fixtures');
const DOWNLOAD_DIR = path.join(TMP_BASE, 'downloads');

fs.mkdirSync(SHOT_DIR, { recursive: true });
fs.rmSync(TMP_BASE, { recursive: true, force: true });
fs.mkdirSync(FIXTURE_DIR, { recursive: true });
fs.mkdirSync(DOWNLOAD_DIR, { recursive: true });

function createFixtures() {
  const header = 'timestamp,PS1,PS2,PS3,PS4,PS5,PS6,EPS1,FS1,TS1,cool_temp_alias,aux_flow_alias';
  const rows = [header];
  for (let i = 0; i < 12; i++) {
    const ps4Val = i === 4 ? '' : (2.6 + 0.02 * i).toFixed(3);
    rows.push(
      [
        `2026-01-01T00:00:${String(i).padStart(2, '0')}Z`,
        (160.5 + 0.2 * i).toFixed(3),
        (109.2 + 0.15 * i).toFixed(3),
        (1.75 + 0.01 * i).toFixed(3),
        ps4Val,
        (9.15 + 0.02 * i).toFixed(3),
        (9.05 + 0.02 * i).toFixed(3),
        (2495.0 + 3.0 * i).toFixed(2),
        (6.2 + 0.05 * i).toFixed(3),
        (45.2 + 0.1 * i).toFixed(3),
        (51.4 + 0.1 * i).toFixed(3),
        (10.1 + 0.03 * i).toFixed(3),
      ].join(','),
    );
  }
  const validCsv = path.join(FIXTURE_DIR, 'valid_10ch_with_unmapped.csv');
  fs.writeFileSync(validCsv, `${rows.join('\n')}\n`, 'utf-8');

  const emptyCsv = path.join(FIXTURE_DIR, 'invalid_empty.csv');
  fs.writeFileSync(emptyCsv, '', 'utf-8');

  const missingColsCsv = path.join(FIXTURE_DIR, 'missing_required_cols.csv');
  fs.writeFileSync(missingColsCsv, 'foo,bar\n1.0,2.0\n3.0,4.0\n5.0,6.0\n', 'utf-8');

  const binary32 = path.join(FIXTURE_DIR, 'unsupported_binary.32');
  const buf = Buffer.alloc(16 * 4);
  for (let i = 0; i < 16; i++) buf.writeFloatLE(i * 1.25 + 0.5, i * 4);
  buf[0] = 0xff;
  buf[1] = 0xfe;
  buf[2] = 0x00;
  buf[3] = 0x80;
  fs.writeFileSync(binary32, buf);

  const invalidNumCsv = path.join(FIXTURE_DIR, 'invalid_numeric.csv');
  fs.writeFileSync(
    invalidNumCsv,
    'PS1,PS2,PS3,PS4,PS5,PS6,EPS1,FS1,TS1\nabc,def,ghi,jkl,mno,pqr,stu,vwx,yz\nfoo,bar,baz,qux,quux,corge,grault,garply,waldo\n',
    'utf-8',
  );

  return { validCsv, emptyCsv, missingColsCsv, binary32, invalidNumCsv };
}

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

async function getBodyText(cdp, sid) {
  return String((await evalJs(cdp, sid, 'document.body ? document.body.innerText : ""')) || '');
}

async function waitForIdle(cdp, sid, timeoutMs = 60000) {
  const start = Date.now();
  await sleep(300);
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

async function waitForAnyText(cdp, sid, texts, timeoutMs = 60000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const hit = await evalJs(
      cdp,
      sid,
      `(() => {
        const txt = document.body ? document.body.innerText : '';
        const targets = ${JSON.stringify(texts)};
        return targets.find(t => txt.includes(t)) || null;
      })()`,
    );
    if (hit) return hit;
    await sleep(350);
  }
  return null;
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

async function isButtonDisabled(cdp, sid, label) {
  return await evalJs(
    cdp,
    sid,
    `(() => {
      const btns = Array.from(document.querySelectorAll('button'));
      const b = btns.find(x => (x.innerText || '').trim().includes(${JSON.stringify(label)}));
      if (!b) return null;
      return Boolean(b.disabled || b.getAttribute('aria-disabled') === 'true');
    })()`,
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
  await sleep(350);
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
  await waitForIdle(cdp, sid);
  return Boolean(clicked);
}

async function selectStreamlitOption(cdp, sid, labelIncludes, optionText) {
  const scrolled = await evalJs(
    cdp,
    sid,
    `(() => {
      const inputs = Array.from(document.querySelectorAll('input[role="combobox"]'));
      const inp = inputs.find(i => (i.getAttribute('aria-label') || '').includes(${JSON.stringify(labelIncludes)}));
      if (!inp) return { ok: false };
      inp.scrollIntoView({ block: 'center' });
      return { ok: true };
    })()`,
  );
  if (!scrolled?.ok) return false;
  await sleep(250);

  const rect = await evalJs(
    cdp,
    sid,
    `(() => {
      const inputs = Array.from(document.querySelectorAll('input[role="combobox"]'));
      const inp = inputs.find(i => (i.getAttribute('aria-label') || '').includes(${JSON.stringify(labelIncludes)}));
      if (!inp) return null;
      const r = inp.getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
    })()`,
  );
  if (!rect) return false;

  await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: rect.x, y: rect.y, button: 'left', clickCount: 1 }, sid);
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: rect.x, y: rect.y, button: 'left', clickCount: 1 }, sid);
  await sleep(350);

  const findOpt = async () =>
    await evalJs(
      cdp,
      sid,
      `(() => {
        const opts = Array.from(document.querySelectorAll('[role="option"], [role="listbox"] li, [data-testid="stSelectboxVirtualDropdown"] li'));
        const opt = opts.find(o => (o.innerText || '').trim() === ${JSON.stringify(optionText)});
        if (!opt) return { found: false };
        opt.scrollIntoView({ block: 'nearest' });
        const r = opt.getBoundingClientRect();
        return { found: true, x: r.left + r.width / 2, y: r.top + r.height / 2 };
      })()`,
    );

  let optInfo = await findOpt();
  if (!optInfo?.found) {
    for (let step = 0; step < 18; step++) {
      await cdp.send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'ArrowDown', code: 'ArrowDown', windowsVirtualKeyCode: 40 }, sid);
      await cdp.send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'ArrowDown', code: 'ArrowDown', windowsVirtualKeyCode: 40 }, sid);
      await sleep(70);
      optInfo = await findOpt();
      if (optInfo?.found) break;
    }
  }

  if (optInfo?.found) {
    await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: optInfo.x, y: optInfo.y, button: 'left', clickCount: 1 }, sid);
    await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: optInfo.x, y: optInfo.y, button: 'left', clickCount: 1 }, sid);
  } else {
    await cdp.send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 }, sid);
    await cdp.send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 }, sid);
  }
  await waitForIdle(cdp, sid);
  return Boolean(
    await evalJs(
      cdp,
      sid,
      `(() => {
        const inputs = Array.from(document.querySelectorAll('input[role="combobox"]'));
        const inp = inputs.find(i => (i.getAttribute('aria-label') || '').includes(${JSON.stringify(labelIncludes)}));
        return Boolean(inp && (inp.value || '').trim() === ${JSON.stringify(optionText)});
      })()`,
    ),
  );
}

async function clearUploadedFiles(cdp, sid) {
  for (let i = 0; i < 5; i++) {
    const deleted = await evalJs(
      cdp,
      sid,
      `(() => {
        const del = document.querySelector('[data-testid="stFileUploaderDeleteBtn"] button, [data-testid="stFileUploader"] button[aria-label*="Remove" i], [data-testid="stFileUploader"] button[aria-label*="Delete" i]');
        if (!del) return false;
        del.click();
        return true;
      })()`,
    );
    if (!deleted) break;
    await waitForIdle(cdp, sid);
  }
}

async function uploadFile(cdp, sid, filePath) {
  await clearUploadedFiles(cdp, sid);
  const { root } = await cdp.send('DOM.getDocument', { depth: -1 }, sid);
  let res = await cdp.send(
    'DOM.querySelector',
    { nodeId: root.nodeId, selector: 'input[data-testid="stFileUploaderDropzoneInput"]' },
    sid,
  );
  if (!res?.nodeId) {
    res = await cdp.send(
      'DOM.querySelector',
      { nodeId: root.nodeId, selector: 'input[type="file"]' },
      sid,
    );
  }
  if (!res?.nodeId) throw new Error('Could not locate file input.');
  await cdp.send('DOM.setFileInputFiles', { nodeId: res.nodeId, files: [filePath] }, sid);
  await sleep(800);
  await waitForIdle(cdp, sid, 90000);
}

async function scrollMainTo(cdp, sid, y) {
  const info = await evalJs(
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
          return {
            tag: el.tagName,
            testid: el.getAttribute('data-testid') || '',
            scrollTop: Math.round(el.scrollTop),
            scrollHeight: Math.round(el.scrollHeight),
            clientHeight: Math.round(el.clientHeight),
          };
        }
      }
      window.scrollTo(0, ${y});
      return {
        tag: 'window',
        testid: '',
        scrollTop: Math.round(window.scrollY),
        scrollHeight: Math.round(document.documentElement.scrollHeight),
        clientHeight: Math.round(window.innerHeight),
      };
    })()`,
  );
  await sleep(400);
  return info;
}

async function setViewport(cdp, sid, width, height) {
  await cdp.send(
    'Emulation.setDeviceMetricsOverride',
    { width, height, deviceScaleFactor: 1, mobile: width < 768 },
    sid,
  );
  await sleep(550);
}

async function inspectLayout(cdp, sid) {
  return await evalJs(
    cdp,
    sid,
    `(() => {
      const main = document.querySelector('[data-testid="stMain"]') || document.body;
      const header = document.querySelector('header[data-testid="stHeader"]');
      const headerBottom = header ? header.getBoundingClientRect().bottom : 0;
      const block = main.querySelector('.block-container') || main;
      const firstEl = Array.from(block.querySelectorAll('h1, h2, h3, .veyra-kicker, .veyra-surface'))
        .find(el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; });
      const firstTop = firstEl ? firstEl.getBoundingClientRect().top : null;
      const headerOverlap = firstTop !== null ? firstTop < Math.max(headerBottom - 4, 0) : false;
      const docOverflow = document.documentElement.scrollWidth > window.innerWidth + 2;

      const kpiIssues = [];
      for (const card of Array.from(main.querySelectorAll('[data-veyra-kpi="true"], .veyra-kpi-card'))) {
        const r = card.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) continue;
        if (r.right > window.innerWidth + 2) kpiIssues.push({ kind: 'card_overflow', right: Math.round(r.right) });
        for (const p of card.querySelectorAll('.veyra-kpi-label, .veyra-kpi-value, .veyra-kpi-sub')) {
          if (p.scrollWidth > p.clientWidth + 2) kpiIssues.push({ kind: 'text_overflow', text: p.innerText.slice(0, 40) });
        }
      }
      const buttonIssues = [];
      for (const b of Array.from(main.querySelectorAll('button'))) {
        const r = b.getBoundingClientRect();
        if (r.width === 0 || r.height === 0 || !(b.innerText || '').trim()) continue;
        if (b.scrollWidth > b.clientWidth + 3 || b.scrollHeight > b.clientHeight + 3 || r.right > window.innerWidth + 2) {
          buttonIssues.push({ text: b.innerText.trim().slice(0, 40) });
        }
      }
      const plotlyIssues = [];
      for (const plot of Array.from(main.querySelectorAll('.js-plotly-plot'))) {
        const title = plot.querySelector('.gtitle');
        const legend = plot.querySelector('.legend');
        if (title && legend) {
          const tr = title.getBoundingClientRect();
          const lr = legend.getBoundingClientRect();
          if (!(lr.right < tr.left || lr.left > tr.right || lr.bottom < tr.top || lr.top > tr.bottom)) {
            plotlyIssues.push({ title: title.textContent });
          }
        }
      }
      const bgColor = getComputedStyle(document.querySelector('.stApp') || document.body).backgroundColor;
      return {
        viewport: { width: window.innerWidth, height: window.innerHeight },
        bgColor,
        headerOverlap,
        docOverflow,
        kpiIssues,
        buttonIssues,
        plotlyIssues,
      };
    })()`,
  );
}

async function saveShot(cdp, sid, filename, shots) {
  await sleep(450);
  const { data } = await cdp.send('Page.captureScreenshot', { format: 'png', fromSurface: true }, sid);
  const outPath = path.join(SHOT_DIR, filename);
  const buf = Buffer.from(data, 'base64');
  fs.writeFileSync(outPath, buf);
  shots.push({ file: filename, bytes: buf.length, captured_at_utc: new Date().toISOString() });
  return outPath;
}

async function waitForDownload(dir, ext, prevFiles, timeoutMs = 15000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const files = fs.readdirSync(dir).filter((f) => f.endsWith(ext) && !f.endsWith('.crdownload'));
    const added = files.find((f) => !prevFiles.has(f));
    if (added) {
      const full = path.join(dir, added);
      if (fs.statSync(full).size > 0) return full;
    }
    await sleep(300);
  }
  return null;
}

async function main() {
  const fixtures = createFixtures();
  const ver = await (await fetch(`${CDP_URL}/json/version`)).json();
  const cdp = new CdpClient(ver.webSocketDebuggerUrl);
  await cdp.connect();

  const { targetId } = await cdp.send('Target.createTarget', { url: 'about:blank' });
  const { sessionId: sid } = await cdp.send('Target.attachToTarget', { targetId, flatten: true });
  await cdp.send('Page.enable', {}, sid);
  await cdp.send('Runtime.enable', {}, sid);
  await cdp.send('DOM.enable', {}, sid);
  await cdp.send('Browser.setDownloadBehavior', {
    behavior: 'allow',
    downloadPath: DOWNLOAD_DIR,
    eventsEnabled: true,
  });

  const shots = [];
  const checks = {};
  const details = {};

  // 0. Load app cleanly (Overview)
  await setViewport(cdp, sid, 1366, 768);
  await cdp.send('Page.navigate', { url: APP_URL }, sid);
  checks.app_loaded_dark_workstation = await waitForText(cdp, sid, 'System Overview & Data Acquisition', 60000);
  await waitForIdle(cdp, sid);
  const ovInitLayout = await inspectLayout(cdp, sid);
  checks.dark_navy_theme_active = ovInitLayout.bgColor === 'rgb(11, 17, 30)';
  details.initial_bg_color = ovInitLayout.bgColor;
  await saveShot(cdp, sid, '01_overview_initial_dark.png', shots);

  // Verify 5-section navigation renders cleanly & Export before analysis blocked on Evidence & Audit
  await clickSidebarNav(cdp, sid, 'Evidence & Audit');
  const noAnalysisMsg = await waitForText(cdp, sid, 'No dataset has been analysed yet', 15000);
  const preDlCount = await evalJs(cdp, sid, `document.querySelectorAll('[data-testid="stDownloadButton"] button').length`);
  checks.export_before_analysis_blocked = Boolean(noAnalysisMsg && preDlCount === 0);

  // Failure cases on Overview
  await clickSidebarNav(cdp, sid, 'Overview');
  await waitForText(cdp, sid, '01 • UPLOAD EXTERNAL OR RAW SENSOR DATA', 15000);
  await scrollMainTo(cdp, sid, 620);

  await uploadFile(cdp, sid, fixtures.emptyCsv);
  const emptyHit = await waitForAnyText(cdp, sid, ['INVALID', 'empty', '0 bytes'], 20000);
  checks.failure_empty_csv_handled = Boolean(emptyHit && (await isButtonDisabled(cdp, sid, 'Validate and Analyse Dataset')) === true);

  await uploadFile(cdp, sid, fixtures.missingColsCsv);
  const missingHit = await waitForAnyText(cdp, sid, ['0/14', 'INVALID'], 20000);
  checks.failure_missing_columns_handled = Boolean(missingHit && (await isButtonDisabled(cdp, sid, 'Validate and Analyse Dataset')) === true);

  await uploadFile(cdp, sid, fixtures.binary32);
  const binHit = await waitForAnyText(cdp, sid, ['INVALID', 'Binary .32', 'explicit'], 20000);
  checks.failure_binary_32_without_schema_handled = Boolean(binHit && (await isButtonDisabled(cdp, sid, 'Validate and Analyse Dataset')) === true);

  await uploadFile(cdp, sid, fixtures.invalidNumCsv);
  const numHit = await waitForAnyText(cdp, sid, ['INVALID', 'non-numeric', 'invalid', '0/14'], 20000);
  checks.failure_invalid_numeric_handled = Boolean(numHit && (await isButtonDisabled(cdp, sid, 'Validate and Analyse Dataset')) === true);

  // Real PS5.txt upload -> INSUFFICIENT COVERAGE + Abstention verification
  await uploadFile(cdp, sid, PS5_PATH);
  const ps5Hit = await waitForText(cdp, sid, 'INSUFFICIENT COVERAGE', 90000);
  const ps5Body = await getBodyText(cdp, sid);
  checks.ps5_upload_verified = Boolean(ps5Hit && ps5Body.includes('1/14') && ps5Body.includes('2205'));
  await clickButtonByText(cdp, sid, 'Validate and Analyse Dataset');
  await waitForText(cdp, sid, 'INSUFFICIENT EVIDENCE — ABSTAINED', 30000);
  await scrollMainTo(cdp, sid, 0);
  await saveShot(cdp, sid, '02_overview_ps5_abstained.png', shots);

  // External CSV mapping + duplicate rejection + stale invalidation + re-run
  await clickButtonByText(cdp, sid, 'Start a new analysis');
  await waitForIdle(cdp, sid);
  await uploadFile(cdp, sid, fixtures.validCsv);
  const mapVisible = await waitForText(cdp, sid, "Column 'cool_temp_alias'", 25000);
  const mappedTs2 = mapVisible && (await selectStreamlitOption(cdp, sid, "Column 'cool_temp_alias'", 'TS2'));
  checks.external_csv_column_mapping_verified = Boolean(mappedTs2 && (await getBodyText(cdp, sid)).includes('10/14'));

  const dupSelected = await selectStreamlitOption(cdp, sid, "Column 'aux_flow_alias'", 'TS2');
  const dupErrorVisible = dupSelected && (await waitForText(cdp, sid, 'Duplicate sensor mapping detected', 15000));
  checks.duplicate_mapping_rejected = Boolean(dupErrorVisible && (await isButtonDisabled(cdp, sid, 'Validate and Analyse Dataset')) === true);

  await selectStreamlitOption(cdp, sid, "Column 'aux_flow_alias'", '(Ignore)');
  await waitForIdle(cdp, sid);
  await clickButtonByText(cdp, sid, 'Validate and Analyse Dataset');
  await waitForText(cdp, sid, 'Analysis ID:', 60000);
  await waitForIdle(cdp, sid);
  const idMatch1 = (await getBodyText(cdp, sid)).match(/Analysis ID:\s*([A-Z0-9-]+)/);
  const analysisId1 = idMatch1 ? idMatch1[1] : null;
  checks.external_csv_analysis_completed = Boolean(analysisId1);

  const changedPolicy = await selectStreamlitOption(cdp, sid, 'Missing data policy', 'forward_fill');
  await waitForIdle(cdp, sid);
  await clickSidebarNav(cdp, sid, 'Evidence & Audit');
  const staleBlockedVisible = Boolean(
    changedPolicy && (await waitForAnyText(cdp, sid, ['previous analysis was invalidated', 'Displayed analysis is stale'], 15000)),
  );
  const staleDlCount = await evalJs(cdp, sid, `document.querySelectorAll('[data-testid="stDownloadButton"] button').length`);
  checks.stale_analysis_invalidated_and_exports_blocked = Boolean(staleBlockedVisible && staleDlCount === 0);
  await saveShot(cdp, sid, '03_stale_analysis_blocked.png', shots);

  await clickSidebarNav(cdp, sid, 'Overview');
  await clickButtonByText(cdp, sid, 'Validate and Analyse Dataset');
  await waitForText(cdp, sid, 'Analysis ID:', 60000);
  await waitForIdle(cdp, sid);
  const idMatch2 = (await getBodyText(cdp, sid)).match(/Analysis ID:\s*([A-Z0-9-]+)/);
  const analysisId2 = idMatch2 ? idMatch2[1] : null;
  checks.rerun_after_config_change_verified = Boolean(analysisId2 && analysisId2 !== analysisId1);

  // Verified UCI Sample Dataset Flow across all 5 Workstation Pages
  await clickButtonByText(cdp, sid, 'Start a new analysis');
  await waitForIdle(cdp, sid);
  await clickButtonByText(cdp, sid, 'Load UCI Sample Dataset');
  await waitForText(cdp, sid, 'Held-out UCI Hydraulic cycle', 20000);
  await clickButtonByText(cdp, sid, 'Validate and Analyse Dataset');
  await waitForText(cdp, sid, 'Analysis ID:', 60000);
  await waitForIdle(cdp, sid);
  await scrollMainTo(cdp, sid, 0);
  await saveShot(cdp, sid, '04_overview_uci_complete.png', shots);

  // Page 2: Sensor Intelligence (all 14 sensors + interactive selection + charts)
  await clickSidebarNav(cdp, sid, 'Sensor Intelligence');
  const siReady = await waitForText(cdp, sid, 'All 14 Physical Sensors — Active Cycle Matrix', 20000);
  const siSelectedFs1 = siReady && (await selectStreamlitOption(cdp, sid, 'Select a physical sensor to inspect', 'FS1'));
  await waitForIdle(cdp, sid);
  const siBody = await getBodyText(cdp, sid);
  checks.sensor_intelligence_14ch_and_selection = Boolean(
    siSelectedFs1 && siBody.includes('FS1') && siBody.includes('PRESENT_AND_QUARANTINED') && siBody.includes('PROVENANCE & JUSTIFICATION'),
  );
  await scrollMainTo(cdp, sid, 0);
  await saveShot(cdp, sid, '05_sensor_intelligence_top.png', shots);
  const siScroll = await scrollMainTo(cdp, sid, 720);
  await saveShot(cdp, sid, '06_sensor_intelligence_deepdive.png', shots);

  // Page 3: Recovery Studio (Steps 1-9 + raw waveform plot + EvidenceGate + Walkthrough Step 3)
  await clickSidebarNav(cdp, sid, 'Recovery Studio');
  const rsReady = await waitForText(cdp, sid, 'STEP 3 — Apply Fault to Raw UCI Waveform Data', 20000);
  await waitForIdle(cdp, sid);
  const rsBodyTop = await getBodyText(cdp, sid);
  checks.recovery_studio_9steps_verified = Boolean(
    rsReady &&
      rsBodyTop.includes('STEP 7 & 8 — EvidenceGate Permission') &&
      rsBodyTop.includes('90% Conformal Interval') &&
      rsBodyTop.includes('raw UCI waveform'),
  );
  await scrollMainTo(cdp, sid, 0);
  await saveShot(cdp, sid, '07_recovery_studio_steps1to6.png', shots);
  await scrollMainTo(cdp, sid, 850);
  await saveShot(cdp, sid, '08_recovery_studio_gate_uncertainty.png', shots);

  // Step 9 Guided 10-Step Walkthrough -> advance to Step 3 (Cycle 4 QUARANTINED)
  await scrollMainTo(cdp, sid, 1500);
  await clickButtonByText(cdp, sid, 'Next Step');
  await waitForIdle(cdp, sid);
  await waitForText(cdp, sid, 'Step 2 (Cycle 3', 15000);
  await sleep(350);
  await clickButtonByText(cdp, sid, 'Next Step');
  await waitForIdle(cdp, sid);
  const rsWalkStep3 = await waitForText(cdp, sid, 'Step 3 (Cycle 4', 15000);
  checks.recovery_studio_step3_walkthrough_verified = Boolean(rsWalkStep3);
  await saveShot(cdp, sid, '09_recovery_studio_step9_walkthrough.png', shots);

  // Page 4: Model Validation
  await clickSidebarNav(cdp, sid, 'Model Validation');
  const mvReady = await waitForText(cdp, sid, 'Model Validation & Scientific Benchmarks', 20000);
  await waitForIdle(cdp, sid);
  const mvBody = await getBodyText(cdp, sid);
  checks.model_validation_verified = Boolean(
    mvReady &&
      mvBody.includes('0.0246') &&
      mvBody.includes('1.11e-16') &&
      mvBody.includes('Observed Unlabelled Raw UCI Alert Rates') &&
      !mvBody.toLowerCase().includes('fault probability'),
  );
  await scrollMainTo(cdp, sid, 0);
  await saveShot(cdp, sid, '10_model_validation_top.png', shots);

  // Page 5: Evidence & Audit + Guarded Export Downloads
  await clickSidebarNav(cdp, sid, 'Evidence & Audit');
  const eaReady = await waitForText(cdp, sid, 'End-to-End Decision Timeline', 20000);
  await waitForIdle(cdp, sid);
  const eaScroll1 = await scrollMainTo(cdp, sid, 0);
  await saveShot(cdp, sid, '11_evidence_audit_timeline.png', shots);
  await scrollMainTo(cdp, sid, 1800);
  await saveShot(cdp, sid, '12_evidence_audit_exports.png', shots);

  const prevDownloads = new Set(fs.readdirSync(DOWNLOAD_DIR));
  const jsonClicked = await clickButtonByText(cdp, sid, 'Explanations (JSON)');
  const jsonFile = jsonClicked ? await waitForDownload(DOWNLOAD_DIR, '.json', prevDownloads, 15000) : null;
  let jsonValid = false;
  if (jsonFile) {
    prevDownloads.add(path.basename(jsonFile));
    const parsed = JSON.parse(fs.readFileSync(jsonFile, 'utf-8'));
    jsonValid = Array.isArray(parsed) && parsed.length === 14 && Boolean(parsed[0]?.sensor_identity);
  }
  const csvClicked = await clickButtonByText(cdp, sid, 'Explanations (CSV)');
  const csvFile = csvClicked ? await waitForDownload(DOWNLOAD_DIR, '.csv', prevDownloads, 15000) : null;
  let csvValid = false;
  if (csvFile) {
    prevDownloads.add(path.basename(csvFile));
    const lines = fs.readFileSync(csvFile, 'utf-8').trim().split(/\r?\n/);
    csvValid = lines.length >= 15 && lines[0].toLowerCase().includes('sensor_identity');
  }
  const mcClicked = await clickButtonByText(cdp, sid, 'Multi-Cycle Summary (JSON)');
  const mcFile = mcClicked ? await waitForDownload(DOWNLOAD_DIR, '.json', prevDownloads, 15000) : null;
  let mcValid = false;
  if (mcFile) {
    const parsedMc = JSON.parse(fs.readFileSync(mcFile, 'utf-8'));
    mcValid = Boolean(parsedMc?.overall_status && parsedMc?.n_cycles_analysed >= 1);
  }
  checks.evidence_audit_and_downloads_verified = Boolean(eaReady && jsonValid && csvValid && mcValid);

  // Five Responsive Viewports across Overview + Sensor Intelligence
  const viewports = [
    [1600, 1000, '13_viewport_1600x1000.png'],
    [1366, 768, '14_viewport_1366x768.png'],
    [1024, 768, '15_viewport_1024x768.png'],
    [768, 1024, '16_viewport_768x1024.png'],
    [390, 844, '17_viewport_390x844.png'],
  ];
  await clickSidebarNav(cdp, sid, 'Overview');
  await waitForIdle(cdp, sid);
  const viewportChecks = {};
  let allViewportsClean = true;
  for (const [w, h, fname] of viewports) {
    await setViewport(cdp, sid, w, h);
    await scrollMainTo(cdp, sid, 0);
    const layout = await inspectLayout(cdp, sid);
    const ok =
      !layout.docOverflow &&
      !layout.headerOverlap &&
      layout.kpiIssues.length === 0 &&
      layout.buttonIssues.length === 0 &&
      layout.plotlyIssues.length === 0;
    if (!ok) allViewportsClean = false;
    viewportChecks[`${w}x${h}`] = { pass: ok, screenshot: fname, ...layout };
    await saveShot(cdp, sid, fname, shots);
  }
  checks.all_5_viewports_clean = allViewportsClean;

  const consoleErrors = cdp.events
    .filter((e) => e.method === 'Runtime.consoleAPICalled' && e.params?.type === 'error')
    .map((e) => e.params.args?.map((a) => a.value || a.description).join(' '));
  const uncaughtExceptions = cdp.events
    .filter((e) => e.method === 'Runtime.exceptionThrown')
    .map((e) => e.params?.exceptionDetails?.text || 'Exception');

  checks.zero_console_errors = consoleErrors.length === 0;
  checks.zero_uncaught_exceptions = uncaughtExceptions.length === 0;

  const failedChecks = Object.entries(checks)
    .filter(([, v]) => v !== true)
    .map(([k]) => k);
  const status = failedChecks.length === 0 ? 'PASS' : 'FAIL';

  const report = {
    status,
    generated_at_utc: new Date().toISOString(),
    url: APP_URL,
    browser: ver.Browser,
    total_checks: Object.keys(checks).length,
    passed_checks: Object.values(checks).filter((v) => v === true).length,
    failed_checks: failedChecks,
    checks,
    details: { ...details, siScroll, eaScroll1 },
    viewport_checks: viewportChecks,
    screenshots_captured: shots,
    console_errors: consoleErrors,
    uncaught_exceptions: uncaughtExceptions,
  };

  fs.writeFileSync(REPORT_JSON, JSON.stringify(report, null, 2), 'utf-8');
  console.log(JSON.stringify(report, null, 2));
  cdp.close();
  if (status !== 'PASS') process.exit(2);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
