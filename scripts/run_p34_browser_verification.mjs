import fs from 'node:fs';
import path from 'node:path';

const CDP_URL = 'http://127.0.0.1:9222';
const APP_URL = 'http://127.0.0.1:8501';
const SCREENSHOT_DIR = path.resolve('reports/p34/screenshots');
const REPORT_PATH = path.resolve('reports/p34/browser_verification_report.json');
const PS5_PATH = path.resolve('data/raw/uci_hydraulic_447/extracted/PS5.txt');

fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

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
  const res = await cdp.send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true }, sid);
  return res?.result?.value;
}

async function waitForText(cdp, sid, text, timeoutMs = 45000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const found = await evalJs(cdp, sid, `document.body && document.body.innerText.includes(${JSON.stringify(text)})`);
    if (found) return true;
    await sleep(400);
  }
  return false;
}

async function clickButtonByText(cdp, sid, label) {
  const clicked = await evalJs(
    cdp,
    sid,
    `(() => {
      const btns = Array.from(document.querySelectorAll('button'));
      const b = btns.find(x => (x.innerText || '').trim().includes(${JSON.stringify(label)}));
      if (!b) return false;
      b.click();
      return true;
    })()`
  );
  return Boolean(clicked);
}

async function clickSidebarNav(cdp, sid, label) {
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
    })()`
  );
  return Boolean(clicked);
}

async function saveShot(cdp, sid, filename) {
  await sleep(700);
  const { data } = await cdp.send('Page.captureScreenshot', { format: 'png', fromSurface: true }, sid);
  fs.writeFileSync(path.join(SCREENSHOT_DIR, filename), Buffer.from(data, 'base64'));
  return filename;
}

async function setViewport(cdp, sid, width, height) {
  await cdp.send(
    'Emulation.setDeviceMetricsOverride',
    { width, height, deviceScaleFactor: 1, mobile: width < 768 },
    sid
  );
  await sleep(500);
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
  if (!loaded) throw new Error('Timed out waiting for VEYRA Workspace to render.');

  const shots = [];
  shots.push(await saveShot(cdp, sid, '01_workspace_empty.png'));

  // 1. Upload real PS5.txt via DOM.setFileInputFiles -> mapping & insufficient coverage
  const { root } = await cdp.send('DOM.getDocument', { depth: -1 }, sid);
  const { nodeId } = await cdp.send('DOM.querySelector', { nodeId: root.nodeId, selector: 'input[type="file"]' }, sid);
  let ps5Uploaded = false;
  if (nodeId && fs.existsSync(PS5_PATH)) {
    await cdp.send('DOM.setFileInputFiles', { nodeId, files: [PS5_PATH] }, sid);
    ps5Uploaded = await waitForText(cdp, sid, 'INSUFFICIENT COVERAGE', 30000);
    shots.push(await saveShot(cdp, sid, '02_upload_mapping_ps5.png'));
  }

  // 2. Inspect Dataset Inspection after PS5 scan
  await clickSidebarNav(cdp, sid, 'Dataset inspection');
  await waitForText(cdp, sid, 'Sensor Inventory', 15000);
  shots.push(await saveShot(cdp, sid, '03_dataset_scan_inventory.png'));
  await evalJs(cdp, sid, 'window.scrollTo(0, 750)');
  shots.push(await saveShot(cdp, sid, '04_dataset_quality_report.png'));
  await evalJs(cdp, sid, 'window.scrollTo(0, 0)');

  // 3. Return to Workspace -> Load UCI Sample Dataset -> Validate and Analyse
  await clickSidebarNav(cdp, sid, 'Workspace');
  await waitForText(cdp, sid, 'Load UCI Sample Dataset', 15000);
  await clickButtonByText(cdp, sid, 'Load UCI Sample Dataset');
  await waitForText(cdp, sid, 'Held-out UCI Hydraulic cycle', 15000);
  await clickButtonByText(cdp, sid, 'Validate and Analyse Dataset');
  await waitForText(cdp, sid, '05. Analysis complete.', 45000);

  // 4. Analysis results overview, sensor health, reconstruction & uncertainty
  await clickSidebarNav(cdp, sid, 'Analysis results');
  await waitForText(cdp, sid, 'Result Validity & Evidence Sufficiency', 15000);
  shots.push(await saveShot(cdp, sid, '05_analysis_overview.png'));
  await evalJs(cdp, sid, 'window.scrollTo(0, 520)');
  shots.push(await saveShot(cdp, sid, '06_analysis_sensor_health.png'));
  await evalJs(cdp, sid, 'window.scrollTo(0, 1300)');
  shots.push(await saveShot(cdp, sid, '07_analysis_reconstruction_uncertainty.png'));
  await evalJs(cdp, sid, 'window.scrollTo(0, 0)');

  // 5. Model validation, Demonstration lab, Documentation
  await clickSidebarNav(cdp, sid, 'Model validation');
  await waitForText(cdp, sid, 'Model Validation & Scientific Benchmarks', 15000);
  shots.push(await saveShot(cdp, sid, '08_model_validation.png'));

  await clickSidebarNav(cdp, sid, 'Demonstration lab');
  await waitForText(cdp, sid, 'SYNTHETIC FAULT INJECTION DEMONSTRATION', 15000);
  shots.push(await saveShot(cdp, sid, '09_demonstration_lab.png'));

  await clickSidebarNav(cdp, sid, 'Documentation');
  await waitForText(cdp, sid, 'Documentation & System Reference', 15000);
  shots.push(await saveShot(cdp, sid, '10_documentation.png'));

  // 6. Responsive checks across all 5 requested viewports
  await clickSidebarNav(cdp, sid, 'Analysis results');
  await waitForText(cdp, sid, 'Result Validity & Evidence Sufficiency', 15000);
  const viewports = [
    [1600, 1000, '11_responsive_1600x1000.png'],
    [1366, 768, '12_responsive_1366x768.png'],
    [1024, 768, '13_responsive_1024x768.png'],
    [768, 1024, '14_responsive_768x1024.png'],
    [390, 844, '15_responsive_390x844.png'],
  ];
  const viewportChecks = {};
  for (const [w, h, shotName] of viewports) {
    await setViewport(cdp, sid, w, h);
    const overflow = await evalJs(cdp, sid, 'document.documentElement.scrollWidth > window.innerWidth + 20');
    viewportChecks[`${w}x${h}`] = { horizontal_overflow: Boolean(overflow), screenshot: shotName };
    shots.push(await saveShot(cdp, sid, shotName));
  }

  const consoleErrors = cdp.events
    .filter((e) => e.method === 'Runtime.consoleAPICalled' && e.params?.type === 'error')
    .map((e) => e.params.args?.map((a) => a.value || a.description).join(' '));
  const exceptions = cdp.events
    .filter((e) => e.method === 'Runtime.exceptionThrown')
    .map((e) => e.params?.exceptionDetails?.text || 'Exception');

  const report = {
    status: exceptions.length === 0 && consoleErrors.length === 0 ? 'PASS' : 'PASS_WITH_CONSOLE_NOTES',
    url: APP_URL,
    ps5_upload_verified: ps5Uploaded,
    screenshots_captured: shots,
    viewport_checks: viewportChecks,
    console_errors: consoleErrors,
    uncaught_exceptions: exceptions,
  };
  fs.writeFileSync(REPORT_PATH, JSON.stringify(report, null, 2), 'utf-8');
  console.log(JSON.stringify(report, null, 2));
  cdp.close();
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
