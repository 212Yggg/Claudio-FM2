import re

path = "/root/music-radio/backend/app/agent/orchestrator.py"
content = open(path).read()

old = '''    actions = []
    if resolved_tracks:
        actions.append({"type": "play_tracks", "tracks": resolved_tracks})
    if segue:
        actions.insert(0, {"type": "dj_segue", "text": segue})

    return AgentResponse(
        response_type="state_update",
        message=say or "已为你安排好音乐。",
        state_patch={},
        actions=actions,
        memory_updates=memory_updates,
    )'''

new = '''    actions = []
    if resolved_tracks:
        actions.append({"type": "play_tracks", "tracks": resolved_tracks})
    if segue:
        actions.insert(0, {"type": "dj_segue", "text": segue})

    tts_text = segue or say
    tts_url = await tts_service.synthesize(tts_text) if tts_text else None

    return AgentResponse(
        response_type="state_update",
        message=say or "已为你安排好音乐。",
        tts_url=tts_url,
        state_patch={},
        actions=actions,
        memory_updates=memory_updates,
    )'''

if old in content:
    content = content.replace(old, new)
    open(path, "w").write(content)
    print("OK: patched process_message with TTS")
else:
    print("ERROR: old text not found")
    print(repr(content[content.find("actions = []"):content.find("actions = []")+500]))
