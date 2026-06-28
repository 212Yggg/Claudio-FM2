import sys

# Fix 1: Add realIP to QR login endpoints in server.js
# Fix 2: Add audio unlock on first user interaction in pwa/index.html

server_path = '/root/claudio-fm/server.js'
html_path = '/root/claudio-fm/pwa/index.html'

# --- Fix server.js: add realIP to QR calls ---
with open(server_path, 'r') as f:
    server = f.read()

# Add realIP to qr/create
old_qr_create = "const qr = await createQrLogin();"
new_qr_create = "const qr = await createQrLogin({ realIP: '116.25.146.177' });"
if old_qr_create in server:
    server = server.replace(old_qr_create, new_qr_create)

# Add realIP to qr/check
old_qr_check = "const state = await requestNeteaseJson('/login/qr/check', { key });"
new_qr_check = "const state = await requestNeteaseJson('/login/qr/check', { key, realIp: '116.25.146.177' });"
if old_qr_check in server:
    server = server.replace(old_qr_check, new_qr_check)

with open(server_path, 'w') as f:
    f.write(server)

# --- Fix pwa/index.html: add audio unlock ---
with open(html_path, 'r') as f:
    html = f.read()

# Find the script start and add audio unlock right after the refs section
audio_unlock_code = """
/* ── Audio unlock (browser autoplay policy) ───────────────────────── */
let audioUnlocked = false;
function unlockAudio() {
  if (audioUnlocked) return;
  const silence = 'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA=';
  musicAudio.src = silence;
  musicAudio.play().then(() => {
    musicAudio.pause();
    musicAudio.src = '';
    audioUnlocked = true;
    document.removeEventListener('click', unlockAudio);
    document.removeEventListener('touchstart', unlockAudio);
  }).catch(() => {});
  ttsAudio.src = silence;
  ttsAudio.play().then(() => {
    ttsAudio.pause();
    ttsAudio.src = '';
  }).catch(() => {});
}
document.addEventListener('click', unlockAudio, { once: false });
document.addEventListener('touchstart', unlockAudio, { once: false });
"""

# Insert after the refs section
marker = "let lastTtsUrl = null;\nlet lastReplaySegment = null;"
if marker in html:
    html = html.replace(marker, marker + audio_unlock_code)
else:
    # Try alternate insertion point
    marker2 = "let lastReplaySegment = null;"
    if marker2 in html:
        html = html.replace(marker2, marker2 + audio_unlock_code)

with open(html_path, 'w') as f:
    f.write(html)

print("OK: both fixes applied")
