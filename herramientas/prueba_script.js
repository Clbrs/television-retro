// Prueba drive/Code.gs con un Apps Script de mentira.  Uso: node prueba_script.js
const fs = require('fs'), vm = require('vm'), path = require('path'), crypto = require('crypto');
const props = {}, cache = {}; let recorridos = 0, codigoDrive = 206, series = 12, romper = false, llamadasProps = 0;
const it = a => { let i = 0; return { hasNext: () => i < a.length, next: () => a[i++] }; };
const id = (t, n) => (t + String(n).padStart(6, '0') + 'x'.repeat(33)).slice(0, 33);
const fich = (nombre, idf, tam) => ({ getName: () => nombre, getId: () => idf, getSize: () => tam, getBlob: () => ({ getDataAsString: () => '', getContentType: () => 'image/jpeg', getBytes: () => [1, 2] }) });
const carpetaSerie = s => ({ getId: () => id('serie', s), getName: () => 'Serie' + s, getFiles: () => it([fich('serie.jpg', id('port', s), 100)]),
  getFoldersByName: n => it([{ getFiles: () => it(Array.from({ length: 60 }, (_, i) => n === 'Video' ? fich(`Serie número ${s} - ${String(i + 1).padStart(2, '0')} - Un título bastante largo con eñes y acentos.mp4`, id('v' + s + '_', i), 2e8 + i) : fich(`${i + 1}.jpg`, id('c' + s + '_', i), 100))) }]) });
const ctx = {
  console: { error() {}, log() {} }, Logger: { log() {} }, Date, JSON, Math, Number, String, Object, Array, isFinite, encodeURIComponent,
  PropertiesService: { getScriptProperties: () => ({
    getProperty: k => (llamadasProps++, k in props ? props[k] : null), setProperty: (k, v) => { if (Buffer.byteLength(v) > 9216) throw new Error('propiedad demasiado grande'); props[k] = v; },
    setProperties: o => { for (const k in o) { if (Buffer.byteLength(o[k]) > 9216) throw new Error('propiedad demasiado grande'); props[k] = o[k]; } },
    deleteProperty: k => { delete props[k]; }, getKeys: () => Object.keys(props), getProperties: () => ({ ...props }) }) },
  CacheService: { getScriptCache: () => ({ get: k => cache[k] ?? null, put: (k, v) => { if (Buffer.byteLength(v) > 100 * 1024) throw new Error('Argument too large'); cache[k] = v; }, remove: k => { delete cache[k]; } }) },
  LockService: { getScriptLock: () => ({ tryLock: () => true, releaseLock() {} }) },
  DriveApp: { getFolderById: () => ({ getFolders: () => { recorridos++; if (romper) throw new Error('Drive caído'); return it(Array.from({ length: series }, (_, s) => carpetaSerie(s))); } }), getFileById: () => fich('x', 'x', 2) },
  ContentService: { MimeType: { TEXT: 1, JSON: 2 }, createTextOutput: t => ({ setMimeType() { return this; }, getContent: () => t }) },
  Utilities: { sleep() {}, base64Encode: b => Buffer.from(b).toString('base64'), DigestAlgorithm: { SHA_256: 1 }, Charset: { UTF_8: 1 }, computeDigest: (_, t) => [...crypto.createHash('sha256').update(t).digest()].map(x => x > 127 ? x - 256 : x) },
  UrlFetchApp: { fetch: (u, o) => { const [d, h] = o.headers.Range.slice(6).split('-').map(Number); return { getResponseCode: () => codigoDrive, getContent: () => Array(codigoDrive === 206 ? h - d + 1 : 5).fill(7) }; } },
  ScriptApp: { getOAuthToken: () => 't' }
};
const codigo = fs.readFileSync(path.join(__dirname, '../drive/Code.gs'), 'utf8');
const K = 'k'.repeat(64); props.CLAVE = K; props.RAIZ_ID = 'raiz';
const pide = o => { const c = vm.createContext({ ...ctx }); vm.runInContext(codigo, c); return c.doPost({ postData: { contents: JSON.stringify(o) } }).getContent(); };   // cada petición, un arranque nuevo
let mal = 0; const bien = (q, c, x = '') => { console.log((c ? '  bien  ' : '  MAL   ') + q, x); if (!c) mal++; };

let cat = JSON.parse(pide({ k: K, a: 'catalogo' }));
bien('720 capítulos: la lista entera se guarda y se lee', cat.series.length === 12 && cat.series[11].capitulos.length === 60, `(${Object.keys(props).filter(k => k.startsWith('CAT_')).length} trozos)`);
bien('recién hecha no es vieja', cat.vieja === false);
const v = cat.series[0].capitulos[0].video, s = cat.series[0].id;
const antes = recorridos; delete cache.catalogo;
pide({ k: K, a: 'trozo', v, d: 0, h: 99 }); pide({ k: K, a: 'guardar', s, n: 3, t: 12.34 }); const e = JSON.parse(pide({ k: K, a: 'estado', s }));
bien('sin caché no se vuelve a recorrer Drive', recorridos === antes);
bien('estado: posición, bloqueo y hora del servidor', e.n === 3 && e.t === 12.3 && e.b === false && Math.abs(e.ahora - Date.now()) < 5000);
const m = JSON.parse(props.CAT); let j = ''; for (let i = 0; i < m.partes; i++) j += props[`CAT_${m.v}_${i}`];
const viejo = JSON.parse(j); viejo.generado = new Date(Date.now() - 2 * 3600e3).toISOString(); j = JSON.stringify(viejo);
for (let i = 0; i < m.partes; i++) props[`CAT_${m.v}_${i}`] = j.substr(i * 4000, 4000); delete cache.catalogo;
cat = JSON.parse(pide({ k: K, a: 'catalogo' }));
bien('con 2 horas contesta enseguida y dice que es vieja', cat.vieja === true && recorridos === antes);
series = 11; cat = JSON.parse(pide({ k: K, a: 'refrescar' }));
bien('refrescar la rehace', cat.series.length === 11 && cat.vieja === false && recorridos === antes + 1);
bien('no deja trozos viejos', new Set(Object.keys(props).filter(k => k.startsWith('CAT_')).map(k => k.split('_')[1])).size === 1);
pide({ k: K, a: 'refrescar' }); bien('refrescar seguido no vuelve a recorrer Drive', recorridos === antes + 1);
delete cache.rehaciendo; romper = true;
bien('Drive caído al refrescar: «!fallo», no «no»', pide({ k: K, a: 'refrescar' }) === '!fallo');
bien('y la lista anterior sigue valiendo', JSON.parse(pide({ k: K, a: 'catalogo' })).series.length === 11); romper = false;
codigoDrive = 503; bien('Drive 503 en un trozo: «!fallo»', pide({ k: K, a: 'trozo', v, d: 0, h: 99 }) === '!fallo');
codigoDrive = 404; bien('fichero borrado: «!cambio»', pide({ k: K, a: 'trozo', v, d: 0, h: 99 }) === '!cambio'); codigoDrive = 206;
bien('vídeo fuera del catálogo: «!cambio»', pide({ k: K, a: 'trozo', v: 'Z'.repeat(33), d: 0, h: 99 }) === '!cambio');
bien('trozo demasiado grande: «!mal»', pide({ k: K, a: 'trozo', v, d: 0, h: 5 * 1024 * 1024 }) === '!mal');
for (const [q, o] of [['sin clave', { a: 'catalogo' }], ['clave mala', { k: 'x'.repeat(64), a: 'estado', s }], ['clave mala en refrescar', { k: 'x'.repeat(64), a: 'refrescar' }], ['clave mala en un trozo', { k: 'x', a: 'trozo', v, d: 0, h: 9 }]]) bien(q + ': «no» y nada más', pide(o) === 'no');
console.log(mal ? `\n${mal} MAL` : '\nTODO BIEN'); process.exit(mal ? 1 : 0);
