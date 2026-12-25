'use strict';

const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const {
  constants: cryptoConstants, createDecipheriv, createHash, generateKeyPairSync, privateDecrypt,
} = require('node:crypto');
const { once } = require('node:events');
const {
  constants, copyFileSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync,
} = require('node:fs');
const { tmpdir } = require('node:os');
const { basename, dirname, join, resolve } = require('node:path');
const test = require('node:test');
const { selectTarget } = require('../bin/brewdoc.cjs');

const PYTHON_FALLBACK = 'Use Python: python -m pip install brewdoc '
  + '(or uv tool install brewdoc / pipx install brewdoc).';

/** Name the native executable of an installation. */
function nativeExecutable(directory) {
  return join(directory, 'node_modules', 'native', 'binary',
    { win32: 'brewdoc.exe' }[process.platform] ?? 'brewdoc');
}

/** Install a test-local launcher beside the actual Node executable. */
function installation(t, nativeVersion = '0.3.1') {
  const directory = mkdtempSync(join(tmpdir(), 'brewdoc npm Unicode-é '));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const executable = nativeExecutable(directory);
  mkdirSync(dirname(executable), { recursive: true });
  mkdirSync(join(directory, 'bin'));
  copyFileSync(resolve(__dirname, '../bin/brewdoc.cjs'), join(directory, 'bin', 'brewdoc.cjs'));
  copyFileSync(process.execPath, executable, constants.COPYFILE_FICLONE);
  writeFileSync(join(directory, 'package.json'), JSON.stringify({
    version: '0.3.1', brewdocTargets: { host: {
      package: 'native', os: process.platform, cpu: process.arch, executable: `binary/${basename(executable)}`,
    } },
  }));
  writeFileSync(join(directory, 'node_modules', 'native', 'package.json'), JSON.stringify({ version: nativeVersion }));
  return { directory, launcher: join(directory, 'bin', 'brewdoc.cjs') };
}

/** Retain independent streams and the caller's final process status. */
function childResult(child) {
  const stdout = [], stderr = [];
  child.stdout.on('data', chunk => stdout.push(chunk));
  child.stderr.on('data', chunk => stderr.push(chunk));
  return once(child, 'close').then(([code, signal]) => ({
    code, signal, stdout: Buffer.concat(stdout), stderr: Buffer.concat(stderr),
  }));
}

/** Copy the encryption CLI beside an ephemeral test-only public key. */
function diagnosticInstallation(t) {
  const directory = mkdtempSync(join(tmpdir(), 'brewdoc diagnostic '));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const workflows = join(directory, '.github', 'workflows');
  mkdirSync(workflows, { recursive: true });
  const helper = join(workflows, 'npm_diagnostic.cjs');
  copyFileSync(resolve(__dirname, '../../.github/workflows/npm_diagnostic.cjs'), helper);
  const { publicKey, privateKey } = generateKeyPairSync('rsa', { modulusLength: 3072 });
  const pem = publicKey.export({ type: 'spki', format: 'pem' });
  writeFileSync(join(directory, '.github', 'npm-diagnostic-public.pem'), pem);
  return { helper, privateKey, pem };
}

/** Recover the fixture only after both OAEP and GCM authentication succeed. */
function decryptDiagnostic(envelope, privateKey) {
  const key = privateDecrypt({ key: privateKey, padding: cryptoConstants.RSA_PKCS1_OAEP_PADDING,
    oaepHash: 'sha256' }, Buffer.from(envelope.encrypted_key, 'base64'));
  const decipher = createDecipheriv('aes-256-gcm', key, Buffer.from(envelope.iv, 'base64'));
  decipher.setAAD(Buffer.from('brewdoc-npm-diagnostic-v1'));
  decipher.setAuthTag(Buffer.from(envelope.tag, 'base64'));
  return Buffer.concat([decipher.update(Buffer.from(envelope.ciphertext, 'base64')), decipher.final()]);
}

const diagnosticContext = Object.freeze({ schema: 1, package: 'brewdoc-linux-x64-glibc', version: '0.3.2',
  tarball_sha256: 'a'.repeat(64), source_sha: 'b'.repeat(40), controller_sha: 'c'.repeat(40),
  run_id: 73, run_attempt: 2, code: 'E403', cause: 'registry-forbidden', summary: 'CANARY_SUMMARY_SECRET' });

test('encrypted diagnostic round trip binds context and rejects a tampered authentication tag', async t => {
  // GIVEN an ephemeral key and a summary at the exact UTF-8 byte limit.
  const { helper, privateKey, pem } = diagnosticInstallation(t);
  const context = { ...diagnosticContext, summary: diagnosticContext.summary + 'é'.repeat(2037) + 'x' };
  const payload = Buffer.from(JSON.stringify(context));
  assert.equal(Buffer.byteLength(context.summary), 4096, 'The accepted summary reaches the exact byte bound');
  // WHEN the real CLI encrypts only this synthetic publication context.
  const child = spawn(process.execPath, [helper], { env: {} });
  const completed = childResult(child);
  child.stdin.end(payload);
  const result = await completed;
  const envelope = JSON.parse(result.stdout);
  // THEN ciphertext recovers the exact context and authentication refuses a changed tag.
  assert.deepEqual({ code: result.code, signal: result.signal, stderr: result.stderr.toString(),
    fields: Object.keys(envelope).sort(), schema: envelope.schema, algorithm: envelope.algorithm,
    key_sha256: envelope.key_sha256,
    sizes: ['encrypted_key', 'iv', 'tag', 'ciphertext'].map(name => Buffer.from(envelope[name], 'base64').length) }, {
    code: 0, signal: null, stderr: '',
    fields: ['algorithm', 'ciphertext', 'encrypted_key', 'iv', 'key_sha256', 'schema', 'tag'],
    schema: 1, algorithm: 'RSA-OAEP-SHA256+A256GCM', key_sha256: createHash('sha256').update(pem).digest('hex'),
    sizes: [384, 12, 16, payload.length],
  }, 'The CLI must emit only the exact bound ciphertext envelope');
  assert.deepEqual(decryptDiagnostic(envelope, privateKey), payload,
    'Decryption must preserve all context and summary bytes');
  assert.equal(result.stdout.includes(Buffer.from(diagnosticContext.summary)), false,
    'The encrypted output cannot contain the plaintext summary');
  const tag = Buffer.from(envelope.tag, 'base64');
  tag[0] ^= 1;
  assert.throws(() => decryptDiagnostic({ ...envelope, tag: tag.toString('base64') }, privateKey), /authenticate/i,
    'A changed GCM tag must refuse plaintext recovery');
});

test('encrypted diagnostic CLI refuses foreign context, extra fields and overflows without output', async t => {
  // GIVEN a working ephemeral key and four invalid synthetic protocol inputs.
  const { helper } = diagnosticInstallation(t);
  const cases = [
    ['unsupported Windows package',
      Buffer.from(JSON.stringify({ ...diagnosticContext, package: 'brewdoc-win32-x64' }))],
    ['unapproved detail field', Buffer.from(JSON.stringify({ ...diagnosticContext, detail: 'CANARY_DETAIL_SECRET' }))],
    ['UTF-8 summary overflow', Buffer.from(JSON.stringify({ ...diagnosticContext, summary: 'é'.repeat(2049) }))],
    ['stdin byte overflow', Buffer.concat([Buffer.from(JSON.stringify(diagnosticContext)), Buffer.alloc(8193, 32)])],
  ];
  assert.equal(cases.length, 4, 'The refusal table stays bounded to distinct protocol failures');
  // WHEN each invalid input reaches the real encryption CLI.
  for (const [name, payload] of cases) {
    const child = spawn(process.execPath, [helper], { env: {} });
    const completed = childResult(child);
    child.stdin.end(payload);
    const result = await completed;
    // THEN failure exposes neither plaintext nor a misleading cipher envelope.
    assert.deepEqual(result, { code: 1, signal: null, stdout: Buffer.alloc(0), stderr: Buffer.alloc(0) },
      `${name} must fail closed with empty streams`);
  }
});

test('forwards literal arguments, Unicode paths, cwd and environment', async t => {
  // GIVEN a native command installed under a space and Unicode path.
  const { directory, launcher } = installation(t);
  assert.equal(readFileSync(join(directory, 'package.json'), 'utf8').includes('0.3.1'), true,
    'Version precondition changed');
  const script = 'process.stdout.write(JSON.stringify({argv:process.argv.slice(1),cwd:process.cwd(),'
    + 'value:process.env.BREWDOC_TEST_VALUE}))';
  const args = ['path with spaces/é.epub', 'literal;$(never)', '"quoted"', '--out', 'out é.md'];
  // WHEN the launcher receives literal arguments and an explicit cwd.
  const child = spawn(process.execPath, [launcher, '-e', script, '--', ...args], {
    cwd: directory, env: { ...process.env, BREWDOC_TEST_VALUE: 'forwarded' },
  });
  child.stdin.end();
  const result = await childResult(child);
  // THEN shell metacharacters and process context pass through unchanged.
  assert.deepEqual({ code: result.code, signal: result.signal, stdout: JSON.parse(result.stdout),
    stderr: result.stderr.toString() }, {
    code: 0, signal: null, stdout: { argv: args, cwd: realpathSync(directory), value: 'forwarded' }, stderr: '',
  }, 'Launcher changed native argv or context');
});

test('inherits concurrent large stdin, stdout and stderr without buffering limits', async t => {
  // GIVEN a native command that writes both streams before consuming stdin.
  const { launcher } = installation(t);
  const count = 2 * 1024 * 1024;
  assert.equal(Buffer.alloc(count).length, 2097152, 'Large-stream precondition changed');
  const script = `process.stdout.write(Buffer.alloc(${count},65));process.stderr.write(Buffer.alloc(${count},66));`
    + "let size=0;process.stdin.on('data',b=>size+=b.length);"
    + "process.stdin.on('end',()=>process.stdout.write(String(size)))";
  // WHEN both output streams and stdin exceed the usual buffered exec limit.
  const child = spawn(process.execPath, [launcher, '-e', script]);
  const completed = childResult(child);
  child.stdin.end(Buffer.alloc(count, 67));
  const result = await completed;
  // THEN every byte reaches its original stream.
  assert.deepEqual(result, {
    code: 0, signal: null,
    stdout: Buffer.concat([Buffer.alloc(count, 65), Buffer.from(String(count))]),
    stderr: Buffer.alloc(count, 66),
  }, 'Inherited streams lost, mixed or truncated bytes');
});

test('preserves the native exit code', async t => {
  // GIVEN an installed command with an unusual exit status.
  const { launcher } = installation(t);
  // WHEN the command exits through the launcher.
  const child = spawn(process.execPath, [launcher, '-e', 'process.exit(17)']);
  child.stdin.end();
  // THEN the status and empty streams pass through exactly.
  assert.deepEqual(await childResult(child), {
    code: 17, signal: null, stdout: Buffer.alloc(0), stderr: Buffer.alloc(0),
  }, 'Native exit status changed');
});

test('every unusable installation refuses with a Python fallback and runs nothing', async t => {
  // GIVEN a missing package, a foreign version, a missing executable and a caller on Windows.
  const absent = installation(t), foreign = installation(t, '0.3.0');
  const empty = installation(t), windows = installation(t);
  rmSync(join(absent.directory, 'node_modules'), { recursive: true });
  rmSync(nativeExecutable(empty.directory));
  const preloader = join(windows.directory, 'windows-platform.cjs');
  writeFileSync(preloader, "Object.defineProperty(process, 'platform', { value: 'win32' });\n");
  const calls = {
    package: [absent.launcher], version: [foreign.launcher], executable: [empty.launcher],
    windows: ['--require', preloader, windows.launcher],
  };
  // WHEN each launcher would otherwise run a native command that prints.
  const results = await Promise.all(Object.entries(calls).map(async ([name, args]) => {
    const child = spawn(process.execPath, [...args, '-e', 'process.stdout.write("should not run")']);
    child.stdin.end();
    const { code, signal, stdout, stderr } = await childResult(child);
    return [name, [code, signal, stdout.toString(), stderr.toString()]];
  }));
  // THEN one line names the cause and the fallback, and stdout stays empty.
  const refusal = reason => [1, null, '', `brewdoc: ${reason}. ${PYTHON_FALLBACK}\n`];
  assert.deepEqual(Object.fromEntries(results), {
    package: refusal('native package native is unavailable; reinstall with optional dependencies'),
    version: refusal('native package version 0.3.0 differs from 0.3.1'),
    executable: refusal('native executable is missing from native'),
    windows: refusal('npm is unsupported on Windows; download the standalone Windows archive from '
      + 'https://github.com/kochetkov-ma/brewdoc/releases'),
  }, 'An unusable installation must name its cause and never start a native command');
});

test('spawn error produces one diagnostic and status one', async t => {
  // GIVEN an existing directory at the selected executable path.
  const { directory, launcher } = installation(t);
  const executable = nativeExecutable(directory);
  rmSync(executable);
  mkdirSync(executable);
  assert.deepEqual(selectTarget({}, process.platform, process.arch, null), undefined,
    'Empty-target precondition changed');
  // WHEN the operating system refuses to spawn that path.
  const child = spawn(process.execPath, [launcher, '--self-check']);
  child.stdin.end();
  const result = await childResult(child);
  // THEN no stack trace, native output or installer replaces the spawn refusal.
  assert.deepEqual({ code: result.code, signal: result.signal, stdout: result.stdout.toString() }, {
    code: 1, signal: null, stdout: '',
  }, 'Spawn failure changed status or stdout');
  assert.match(result.stderr.toString().replace(PYTHON_FALLBACK, 'FALLBACK'),
    /^brewdoc: cannot launch native executable: (EACCES|EPERM|UNKNOWN)\. FALLBACK\n$/,
    'Spawn failure emitted an unexpected diagnostic');
});

test('selects a binary only for an admitted system, libc and architecture', () => {
  // GIVEN one Linux package for glibc 2.35 or newer, and old metadata that still lists Windows.
  const linux = { os: 'linux', cpu: 'x64', libc: 'glibc', minimumLibc: '2.35' };
  const windows = { os: 'win32', cpu: 'x64', package: 'brewdoc-win32-x64', executable: 'binary/brewdoc.exe' };
  // WHEN the exact minimum, an older libc, musl, another architecture and Windows ask for a package.
  const selected = [['linux', 'x64', '2.35'], ['linux', 'x64', '3.0'], ['linux', 'x64', '2.34'], ['linux', 'x64', null],
    ['linux', 'arm64', '2.39'], ['win32', 'x64', null]].map(host => selectTarget({ linux, windows }, ...host));
  // THEN only a glibc that is new enough reaches a native executable.
  assert.deepEqual(selected, [linux, linux, undefined, undefined, undefined, undefined],
    'An unsupported host selected a binary');
});

test('forwards SIGTERM and preserves signal termination', {
  skip: process.platform === 'win32', timeout: 5000,
}, async t => {
  // GIVEN a running native child in the launcher's owned process group.
  const { launcher } = installation(t);
  const script = 'process.stdout.write(String(process.pid));setInterval(()=>{},1000)';
  const child = spawn(process.execPath, [launcher, '-e', script]);
  const completed = childResult(child);
  const [ready] = await once(child.stdout, 'data');
  const nativePid = Number(ready.toString());
  assert.equal(Number.isInteger(nativePid), true, 'Native child readiness changed');
  // WHEN only the launcher receives a cancellation signal.
  child.kill('SIGTERM');
  const result = await completed;
  // THEN the native process is gone and the caller sees SIGTERM.
  assert.deepEqual({ code: result.code, signal: result.signal, stderr: result.stderr.toString() }, {
    code: null, signal: 'SIGTERM', stderr: '',
  }, 'Signal status or cleanup changed');
  assert.throws(() => process.kill(nativePid, 0), { code: 'ESRCH' }, 'Native child survived launcher cancellation');
});
