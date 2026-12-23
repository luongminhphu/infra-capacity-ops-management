/* Kiểm kê tủ rack (KT): read the serial labels in front of a rack (live camera, photo, hand scanner, typed) and compare them with the
   diagram. The server compares (api.racks.checkRack), this file only collects codes. Nothing is moved. A run survives a locked phone:
   codes + ticks stay in localStorage until saved. Loaded with racks.js. */
const RC_MAX_AGE = 24 * 3600 * 1000, RC_MAX_CODES = 500, RC_MAX_CODE = 256;      // the last two = racks/check.py
let rcRun = null;                 // { rack, codes, ticked, startedAt, user, res, seq }
let rcWorker = null, rcTurn = Promise.resolve();      // one picture at a time: a photo waits for the frame being read

const rcKey = (id) => `ico.rackCheck.${id}`;
const rcUser = () => (currentUser && currentUser.username) || '';
function rcStore() {
  const { rack, codes, ticked, startedAt, user } = rcRun;
  try { localStorage.setItem(rcKey(rack.id), JSON.stringify({ codes, ticked, startedAt, user })); } catch (e) { /* private mode: the run lives in memory */ }
}
function rcForget(id) { try { localStorage.removeItem(rcKey(id)); } catch (e) { /* nothing was kept */ } }

/* Decode one ImageData in the worker → { codes } or { error }; never hangs (a blocked worker file or wasm answers with an error). */
function rcDecode(img) {
  const one = () => new Promise(resolve => {
    const done = (r) => { clearTimeout(timer); if (r.error && rcWorker) { rcWorker.terminate(); rcWorker = null; } resolve(r); };
    const timer = setTimeout(() => done({ error: 'timeout' }), 20000);
    const h = ASSET_H['js/scan_worker.js'];
    try { rcWorker ??= new Worker(`/js/scan_worker.js${h ? `?h=${h}` : ''}`); } catch (e) { done({ error: String(e) }); return; }
    rcWorker.onmessage = (ev) => done(ev.data);
    rcWorker.onerror = (ev) => done({ error: ev.message || 'worker' });
    rcWorker.postMessage(img, [img.data.buffer]);
  });
  return (rcTurn = rcTurn.then(one));
}
/* A video frame / photo as ImageData, longest side ≤ max. One canvas for all: iOS caps the total canvas memory of a page. */
const rcCanvas = document.createElement('canvas');
function rcPixels(src, w, h, max) {
  const k = Math.min(1, max / Math.max(w, h)), c = rcCanvas;
  c.width = Math.round(w * k); c.height = Math.round(h * k);
  const g = c.getContext('2d', { willReadFrequently: true });
  g.drawImage(src, 0, 0, c.width, c.height);
  return g.getImageData(0, 0, c.width, c.height);
}
const rcNoReader = (error) => (error === 'timeout' ? 'Bộ đọc mã chưa tải xong (mạng chậm). Thử lại, hoặc nhập serial bằng tay.' : 'Trình duyệt này không đọc được mã từ hình. Nhập serial bằng tay ở ô bên trên.');

/** @param {{ id: number, name: string }} rack */
async function rcOpen(rack) {
  let kept = null;
  try { kept = JSON.parse(localStorage.getItem(rcKey(rack.id)) || 'null'); } catch (e) { /* unreadable: start over */ }
  if (kept && !(Array.isArray(kept.codes) && Array.isArray(kept.ticked))) kept = null;
  if (kept && (kept.user !== rcUser() || Date.now() - kept.startedAt > RC_MAX_AGE)
      && !await uiConfirm(`Tủ ${rack.name} có lượt kiểm kê dở của ${kept.user || '?'} từ ${uiDateTime(new Date(kept.startedAt).toISOString())}. Làm tiếp lượt đó?`,
        { okLabel: 'Làm tiếp', cancelLabel: 'Làm lại từ đầu', danger: false })) {
    if ($('#uiConfirm').returnValue !== 'no') return;      // Esc is not "start over"
    kept = null;
  }
  rcRun = { rack, codes: kept ? kept.codes : [], ticked: kept ? kept.ticked : [], startedAt: kept ? kept.startedAt : Date.now(), user: rcUser(), res: null, seq: 0 };
  rcDialog();
}

function rcDialog() {
  const live = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);      // only on HTTPS (or localhost)
  uiPanelDialog(`Kiểm kê tủ ${esc(rcRun.rack.name)}`, `<div class="rc">
      <div class="rc-cam" id="rcCam" hidden><video id="rcVideo" playsinline muted></video><button class="btn btn-secondary btn-sm" type="button" id="rcTorch" aria-pressed="false" hidden>Đèn</button></div>
      <div class="rc-in">
        ${live ? '<button class="btn btn-secondary" type="button" id="rcLive"><i data-lucide="camera"></i><span>Bật camera</span></button>' : ''}
        <label class="btn btn-secondary" for="rcPhoto"><i data-lucide="image"></i>Chụp nhãn</label><input type="file" id="rcPhoto" accept="image/*" capture="environment" class="sr-only">
        <form class="rc-type" id="rcType"><label class="sr-only" for="rcCode">Serial hoặc mã tài sản</label><input id="rcCode" class="mono" maxlength="256" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="Serial, mã tài sản">
          <button class="btn btn-secondary" type="submit">Thêm</button></form></div>
      ${live ? '' : '<p class="muted-sub">Quét liên tục bằng camera cần mở ICO qua HTTPS. Chụp nhãn và nhập mã vẫn dùng được.</p>'}
      <p class="rc-last" id="rcLast" role="status"></p>
      <div id="rcRes" aria-busy="true"></div></div>`,
  `<button class="btn btn-ghost btn-sm" type="button" id="rcReset">Làm lại</button><span class="src-spacer"></span>
   <button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button><button class="btn btn-primary btn-sm" type="button" id="rcSave" disabled>Lưu kết quả</button>`);
  if (live) $('#rcLive').onclick = rcCamera;
  $('#rcPhoto').onchange = rcPhoto;
  $('#rcType').onsubmit = (e) => {
    e.preventDefault();
    const box = $('#rcCode'), code = box.value.trim();
    box.value = '';
    if (code) rcAdd([code]);
  };
  $('#rcReset').onclick = async () => {
    if (rcRun.codes.length + rcRun.ticked.length && !await uiConfirm('Bỏ các mã đã quét của lượt này?', { okLabel: 'Làm lại' })) return;
    rcForget(rcRun.rack.id);
    Object.assign(rcRun, { codes: [], ticked: [], startedAt: Date.now() });
    uiSetStatus('#rcLast', '');
    rcCompare();
  };
  $('#rcSave').onclick = rcSave;
  $('#rcRes').onclick = rcAct;
  $('#rcRes').onchange = (e) => {
    const id = Number(e.target.dataset.rcTick);
    rcRun.ticked = e.target.checked ? [...rcRun.ticked, id] : rcRun.ticked.filter(x => x !== id);
    rcStore(); rcCompare();
  };
  rcCompare();
}

/* New codes in: remember, compare, say what the last one was. */
async function rcAdd(codes) {
  const short = codes.filter(c => c.length <= RC_MAX_CODE), fresh = short.filter(c => !rcRun.codes.includes(c));
  if (!fresh.length) { uiSetStatus('#rcLast', short.length ? `Mã ${short[0]} đã có.` : 'Mã quá dài, không phải serial.'); return; }
  if (rcRun.codes.length + fresh.length > RC_MAX_CODES) { uiSetStatus('#rcLast', `Lượt này đã đủ ${RC_MAX_CODES} mã. Lưu kết quả hoặc bỏ bớt mã không có trong sổ.`, 'error'); return; }
  rcRun.codes.push(...fresh);
  rcStore();
  if (navigator.vibrate) navigator.vibrate(60);
  await rcCompare();
  const r = rcRun.res, c = fresh.find(x => r && r.expected.some(e => e.code === x)) || fresh[0];
  if (!r) return;
  const hit = r.expected.find(e => e.code === c), other = r.extra.find(e => e.code === c), un = r.unknown.find(u => u.code === c);
  uiSetStatus('#rcLast', hit ? `Thấy ${hit.name} (${hit.uText})` : other ? `${other.name}: sổ ghi ${other.where}` : un ? `${c}: ${un.seen || 'không có trong sổ'}` : `${c}: thiết bị đã thấy`, hit ? 'ok' : 'warn');
}

async function rcCompare() {
  const run = rcRun, seq = ++run.seq;
  uiMarkClean();                                       // the run is kept on the phone: closing loses nothing, no "unsaved" question
  try {
    const res = await api.racks.checkRack(run.rack.id, { body: { codes: run.codes, ticked: run.ticked } });
    if (run !== rcRun || seq !== run.seq || !$('#rcRes')) return;      // a later answer is on its way
    run.res = res;
    uiSetStatus('#spDialogMsg', '');
    rcRender();
  } catch (err) { if ($('#rcRes')) uiSetStatus('#spDialogMsg', `Chưa so được với sơ đồ: ${err.message} Mã đã quét vẫn giữ trên máy này.`, 'error'); }
}

function rcRender() {
  const r = rcRun.res, box = $('#rcRes'), open = [...box.querySelectorAll('details[open]')].map(d => d.id);
  const missing = r.expected.filter(e => e.state === 'missing'), found = r.expected.filter(e => e.state === 'found');
  const seen = r.unknown.filter(u => u.seen), noise = r.unknown.filter(u => !u.seen);
  const sub = (e) => `<span class="muted-sub">${esc(e.uText)}${e.model ? ` · ${esc(e.model)}` : ''} · ${e.serial ? `SN <span class="mono">${esc(e.serial)}</span>` : 'chưa có SN'}</span>`;
  const tick = (e) => `<label class="rc-tick"><input type="checkbox" data-rc-tick="${e.id}"${e.ticked ? ' checked' : ''}${e.code ? ' disabled' : ''}><span class="sr-only">${esc(e.name)}: </span>Thấy tận mắt</label>`;
  const drop = (code) => `<button class="btn btn-ghost btn-sm" type="button" data-rc-drop="${esc(code)}" aria-label="${esc(`Bỏ mã ${code}`)}"><i data-lucide="x"></i></button>`;
  const make = (code) => `<button class="btn btn-secondary btn-sm" type="button" data-rc-new="${esc(code)}">Tạo thiết bị</button>`;
  const sec = (title, rows) => `<section><h3 class="rc-sec">${title}</h3><ul class="rc-list">${rows}</ul></section>`;
  const fold = (id, title, rows) => `<details id="${id}"${open.includes(id) ? ' open' : ''}><summary>${title}</summary><ul class="rc-list">${rows}</ul></details>`;
  box.innerHTML = `<p class="rc-sum"><b>Thấy ${fmtInt(r.found)}/${fmtInt(r.total)}</b> thiết bị của tủ${r.extraCount ? ` · <b>${fmtInt(r.extraCount)} lạ</b>` : ''}</p>
    ${missing.length ? sec(`Chưa thấy (${fmtInt(missing.length)})`, missing.map(e => `<li><div><b>${esc(e.name)}</b>${sub(e)}</div>${tick(e)}</li>`).join(''))
      : r.total ? uiNote('Đã thấy đủ thiết bị của tủ.', 'ok') : uiNote('Sổ chưa đặt thiết bị nào vào tủ này. Mã quét được sẽ nằm ở mục Lạ.')}
    ${r.extraCount ? sec(`Lạ trong tủ (${fmtInt(r.extraCount)})`, r.extra.map((e, i) => `<li><div><b>${esc(e.name)}</b><span class="muted-sub">Sổ ghi: ${esc(e.where)}${e.serial ? ` · SN <span class="mono">${esc(e.serial)}</span>` : ''}</span></div>
        <span class="rc-btns">${e.canPlace ? `<button class="btn btn-secondary btn-sm" type="button" data-rc-place="${i}">Đặt vào tủ này</button>` : ''}${drop(e.code)}</span></li>`).join('')
      + seen.map(u => `<li><div><b class="mono">${esc(u.code)}</b><span class="muted-sub">${esc(u.seen)}</span></div><span class="rc-btns">${u.duplicate ? '' : make(u.code)}${drop(u.code)}</span></li>`).join('')) : ''}
    ${found.length ? fold('rcFound', `Đã thấy (${fmtInt(found.length)})`, found.map(e => `<li><div><b>${esc(e.name)}</b>${sub(e)}</div>${e.code ? drop(e.code) : tick(e)}</li>`).join('')) : ''}
    ${noise.length ? fold('rcNoise', `Mã không có trong sổ (${fmtInt(noise.length)})`, noise.map(u => `<li><div><b class="mono">${esc(u.code)}</b><span class="muted-sub">Thường là mã khác trên nhãn (P/N, MAC). Không tính vào kết quả.</span></div><span class="rc-btns">${make(u.code)}${drop(u.code)}</span></li>`).join('')) : ''}`;
  box.removeAttribute('aria-busy');
  /** @type {HTMLButtonElement} */ ($('#rcSave')).disabled = !(rcRun.codes.length || rcRun.ticked.length);
  refreshIcons();
}

/* Buttons of the lists. Place / create use the forms of their own pages; when that dialog closes the run is back on screen. */
async function rcAct(e) {
  const b = e.target.closest('button'), run = rcRun;
  if (!b) return;
  const back = () => $('#spDialog').addEventListener('close', () => { rcRun = run; rcDialog(); }, { once: true });
  if (b.dataset.rcDrop) { run.codes = run.codes.filter(c => c !== b.dataset.rcDrop); rcStore(); uiSetStatus('#rcLast', ''); rcCompare(); return; }
  if (b.dataset.rcPlace) {
    const x = run.res.extra[Number(b.dataset.rcPlace)];
    await rkPlaceForm({ id: x.id, name: x.name, model: x.model, declaredW: x.declaredW, uStart: null, uHeight: x.uHeight, face: x.face, feed: x.feed }, run.rack.id);
    back();
    return;
  }
  if (b.dataset.rcNew) {
    const code = b.dataset.rcNew;
    try { await uiRequire('dcassets'); await dcCreate(null); } catch (err) { uiSetStatus('#spDialogMsg', err.message, 'error'); return; }
    $('#dcfPaste').value = (run.res.unknown.find(u => u.code === code) || {}).serial || code;      // a QR may hold a link around the serial
    $('#dcfLookup').click();
    back();
  }
}

async function rcSave() {
  const run = rcRun, left = run.res ? run.res.total - run.res.found : 0;
  if (left && !await uiConfirm(`Còn ${fmtInt(left)} thiết bị chưa thấy. Lưu kết quả kiểm kê?`, { okLabel: 'Lưu kết quả', danger: false })) return;
  rkTry(async () => {
    const r = await api.racks.checkRack(run.rack.id, { body: { codes: run.codes, ticked: run.ticked, save: true } });
    rcForget(run.rack.id);
    uiToast(`Đã lưu kiểm kê tủ ${run.rack.name}: thấy ${r.found}/${r.total}${r.extraCount ? `, ${r.extraCount} lạ` : ''}.`);
  });
}

/* One photo of a label (works without HTTPS too: the phone's own camera app takes it). */
async function rcPhoto(e) {
  const input = e.target, file = input.files[0];
  if (!file) return;
  uiSetStatus('#rcLast', 'Đang đọc ảnh…');
  let r;
  try {
    const bmp = await createImageBitmap(file);
    r = await rcDecode(rcPixels(bmp, bmp.width, bmp.height, 2600));
    bmp.close();
  } catch (err) { r = { codes: [], bad: true }; }
  input.value = '';
  uiMarkClean();
  if (!$('#rcLast')) return;
  if (r.error) uiSetStatus('#rcLast', rcNoReader(r.error), 'error');
  else if (r.codes.length) rcAdd(r.codes);
  else uiSetStatus('#rcLast', r.bad ? 'Không mở được ảnh này.' : 'Không thấy mã nào trong ảnh. Chụp gần và nét hơn, hoặc nhập tay.', 'warn');
}

/* Live camera: one frame at a time; a code counts after two frames in a row agree (a half-read barcode rarely repeats). */
async function rcCamera() {
  const btn = $('#rcLive'), video = /** @type {HTMLVideoElement} */ ($('#rcVideo')), cam = $('#rcCam'), torch = $('#rcTorch');
  if (video.srcObject) { rcStop(video); return; }
  btn.disabled = true;
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: 'environment', width: { ideal: 1920 }, height: { ideal: 1080 } } }); }
  catch (err) {
    uiSetStatus('#rcLast', err.name === 'NotAllowedError' ? 'Chưa cho phép ICO dùng camera. Mở quyền camera cho trang này trong cài đặt trình duyệt, hoặc dùng Chụp nhãn.' : 'Không mở được camera. Dùng Chụp nhãn hoặc nhập mã.', 'error');
    return;
  } finally { btn.disabled = false; }
  video.srcObject = stream;
  cam.hidden = false;
  btn.querySelector('span').textContent = 'Tắt camera';
  const track = stream.getVideoTracks()[0], caps = track.getCapabilities ? track.getCapabilities() : {};
  torch.hidden = !('torch' in caps);
  torch.onclick = () => {
    const on = torch.getAttribute('aria-pressed') !== 'true';
    track.applyConstraints(/** @type {MediaTrackConstraints} */ ({ advanced: [{ torch: on }] })).then(() => torch.setAttribute('aria-pressed', String(on)), () => { torch.hidden = true; });
  };
  video.play().catch(() => { /* the loop below ends when nothing is shown */ });
  let before = [];
  // The camera must not outlive what the user sees: another form in the dialog, a closed dialog or a hidden tab all end the loop.
  const seen = () => video.srcObject === stream && track.readyState === 'live' && !document.hidden && video.isConnected && video.offsetParent;
  try {
    while (seen()) {
      if (video.videoWidth) {
        const r = await rcDecode(rcPixels(video, video.videoWidth, video.videoHeight, 1600));
        if (!seen()) break;
        if (r.error) { uiSetStatus('#rcLast', rcNoReader(r.error), 'error'); break; }
        const sure = r.codes.filter(c => before.includes(c) && !rcRun.codes.includes(c));
        before = r.codes;
        if (sure.length) await rcAdd(sure);
      }
      await new Promise(res => setTimeout(res, 120));
    }
  } catch (err) { uiSetStatus('#rcLast', 'Camera dừng vì lỗi. Bật lại, hoặc dùng Chụp nhãn.', 'error'); }
  finally { if (video.srcObject === stream) rcStop(video); }
}
function rcStop(video) {
  video.srcObject.getTracks().forEach(t => t.stop());
  video.srcObject = null;
  if (!video.isConnected) return;
  $('#rcCam').hidden = true;
  $('#rcTorch').setAttribute('aria-pressed', 'false');
  $('#rcLive').querySelector('span').textContent = 'Bật camera';
}
