/* Barcode / QR decoder of the rack stock-take (rack_check.js), off the main thread. WebAssembly needs 'wasm-unsafe-eval': only this
   file is served with that CSP (backend http_guard.py), the page keeps its own. In: ImageData. Out: { codes } or { error }. */
importScripts('/vendor/zxing-reader-3.1.9.js');
ZXingWASM.setZXingModuleOverrides({ locateFile: () => '/vendor/zxing-reader-3.1.9.wasm' });
onmessage = async (ev) => {
  try {
    const found = await ZXingWASM.readBarcodes(ev.data, { formats: ['Code128', 'Code39', 'QRCode', 'DataMatrix'], tryHarder: true });
    postMessage({ codes: found.map(r => r.text.trim()).filter(Boolean) });
  } catch (err) { postMessage({ error: String(err && err.message || err) }); }
};
