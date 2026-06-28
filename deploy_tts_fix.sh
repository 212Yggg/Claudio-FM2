#!/bin/bash
# Deploy fixed TTS service (subprocess-based) to server
# Run from local machine: bash deploy_tts_fix.sh

SERVER="root@YOUR_SERVER_IP"
SSH="ssh -i ~/.ssh/id_music_radio"
SCP="scp -i ~/.ssh/id_music_radio"

echo "=== Uploading fixed tts.py ==="
$SCP tts_fixed.py $SERVER:/root/music-radio/backend/app/services/tts.py

echo "=== Uploading and running orchestrator TTS patch ==="
$SCP patch_orchestrator_tts.py $SERVER:/root/music-radio/backend/patch_orchestrator_tts.py
$SSH $SERVER "cd /root/music-radio/backend && .venv/bin/python patch_orchestrator_tts.py"

echo "=== Ensuring edge-tts CLI is in PATH for venv ==="
$SSH $SERVER "cd /root/music-radio/backend && .venv/bin/pip install edge-tts -q && .venv/bin/edge-tts --version"

echo "=== Clearing old TTS cache (failed empty files) ==="
$SSH $SERVER "rm -f /root/music-radio/backend/static/tts/*.mp3"

echo "=== Quick standalone test (via python -m, same as service will use) ==="
$SSH $SERVER "cd /root/music-radio/backend && .venv/bin/python -m edge_tts --voice zh-CN-YunxiNeural --text '欢迎收听你的私人电台' --write-media /tmp/tts_test.mp3 && ls -la /tmp/tts_test.mp3"

echo "=== Restarting backend ==="
$SSH $SERVER "cd /root/music-radio && docker compose restart backend 2>/dev/null || (cd /root/music-radio/backend && pkill -f uvicorn; sleep 1; cd /root/music-radio/backend && .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 &)"

echo "=== Wait for startup ==="
sleep 3

echo "=== Test TTS via API ==="
$SSH $SERVER 'curl -s -X POST http://localhost:8000/api/chat -H "Content-Type: application/json" -H "Authorization: Bearer $(curl -s -X POST http://localhost:8000/api/auth/login -H "Content-Type: application/json" -d "{\"username\":\"test\",\"password\":\"test123\"}" | python3 -c "import sys,json;print(json.load(sys.stdin).get(\"access_token\",\"\"))")" -d "{\"message\":\"来点轻松的音乐\"}" | python3 -m json.tool'

echo "=== Check if TTS file was created ==="
$SSH $SERVER "ls -la /root/music-radio/backend/static/tts/"

echo "=== Done ==="
