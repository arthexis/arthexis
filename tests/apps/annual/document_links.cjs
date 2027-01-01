const assert = require('node:assert/strict');
const location = new URL('https://arthexis.com/1967/12/26');
function link(href) {
  const a = new URL(href, location);
  a.textContent = 'Fuente';
  a.append = text => a.textContent += text;
  a.setAttribute = (name, value) => a[name] = value;
  documentLink(a);
  return a;
}
function reviewed(url) {
  const a = link(url);
  assert.equal(a.target, '_blank');
  assert.equal(a.rel, 'noopener noreferrer');
  assert.ok(a['aria-label'].includes(a.textContent));
  assert.equal(a.download, undefined);
  return a;
}

const unam = 'https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856';
const memoria = 'https://memoria.uanl.mx/index.php/mu/article/download/';
for (const [pdf, page] of [[unam,174], [memoria+'399/398/400',11], [memoria+'145/145/144',2]]) {
  const a = reviewed(pdf+'#page='+page);
  assert.equal(a.origin, new URL(pdf).origin);
  assert.equal(a.pathname, '/plugins/generic/pdfJsViewer/pdf.js/web/viewer.html');
  assert.equal(a.searchParams.get('file'), pdf);
  assert.equal(a.hash, '#page='+page);
}
assert.equal(reviewed(memoria+'170/170#page=1').searchParams.get('file'), memoria+'170/170/169');
const record = reviewed('https://bagn.archivos.gob.mx/index.php/legajos/article/download/1855/1850/#page=2');
assert.equal(record.href, 'https://bagn.archivos.gob.mx/index.php/legajos/article/view/1855');
assert.match(record.textContent, /ficha · p\. 2/);
const download = 'https://ageconsearch.umn.edu/record/278344/files/ers-report-479.pdf#page=37';
assert.equal(reviewed(download).href, download);
assert.match(reviewed(download).textContent, /descargar PDF/);

// Preserve ordinary PDFs and unverified variants byte-for-byte, never pass
// arbitrary URLs, fragments or query parameters into a viewer.
for (const href of ['https://example.org/a.PDF?edition=1#page=2', unam+'?file=other',
                    unam+'#page=1&x=y', unam+'0', unam.replace('.unam.mx', '.example.org')]) {
  assert.equal(reviewed(href).href, href);
}
for (const href of ['/1967/12/14', '/local.pdf', 'https://example.org/news?x=story.pdf',
                    'https://example.org/catalogue', 'https://example.org/article/view/12']) {
  const a = link(href);
  assert.equal(a.href, new URL(href, location).href);
  assert.equal(a.target, undefined);
  assert.equal(a.textContent, 'Fuente');
}

const issue = 'https://sidof.segob.gob.mx/notas/getNewsletter/30-12-1965/Matutina/200016';
assert.equal(reviewed(issue+'#page=155').searchParams.get('pagina'), '123');
assert.equal(reviewed(issue+'#page=156').href, issue+'#page=156');
assert.match(reviewed(issue+'#page=156').textContent, /descargar PDF/);
