"""
Patch orchestrator.py to integrate TTS via subprocess-based edge-tts service.
Handles both process_message and _fallback_response paths.
Run on server: cd /root/music-radio/backend && .venv/bin/python patch_orchestrator_tts.py
"""

path = "/root/music-radio/backend/app/agent/orchestrator.py"
content = open(path).read()

# Step 1: Add import for tts_service (if not already present)
import_line = "from app.services.tts import tts_service"
if import_line not in content:
    # Insert after the last existing import
    anchor = "from app.services.ncm import NCMService"
    if anchor in content:
        content = content.replace(anchor, f"{anchor}\nfrom app.services.tts import tts_service")
        print("OK: added tts_service import")
    else:
        print("ERROR: cannot find NCMService import to anchor TTS import")
else:
    print("SKIP: tts_service import already present")

# Step 2: Patch process_message return to include tts_url
old_process_return = """    actions = []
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
    )"""

new_process_return = """    actions = []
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
    )"""

if old_process_return in content:
    content = content.replace(old_process_return, new_process_return)
    print("OK: patched process_message with TTS")
elif "tts_url=tts_url" in content and "tts_text = segue or say" in content:
    print("SKIP: process_message already patched")
else:
    print("WARNING: process_message patch target not found - may already be modified")
    # Try alternate match (with tts already partially there)
    if "tts_url=tts_url" not in content:
        print("ERROR: Could not patch process_message")

# Step 3: Patch _fallback_response (intent path) to include tts_url
old_intent_return = """        msg = _INTENT_MESSAGES.get(intent.intent_type, "已调整。")
        return AgentResponse(
            response_type="state_update",
            message=msg,
            state_patch=intent.state_patch,
            actions=[{"type": "play_tracks", "tracks": resolved}],
        )"""

new_intent_return = """        msg = _INTENT_MESSAGES.get(intent.intent_type, "已调整。")
        tts_url = await tts_service.synthesize(msg)
        return AgentResponse(
            response_type="state_update",
            message=msg,
            tts_url=tts_url,
            state_patch=intent.state_patch,
            actions=[{"type": "play_tracks", "tracks": resolved}],
        )"""

if old_intent_return in content:
    content = content.replace(old_intent_return, new_intent_return)
    print("OK: patched _fallback_response intent path with TTS")
elif "tts_url=tts_url" in content and "intent.state_patch" in content:
    print("SKIP: _fallback_response intent path already patched")
else:
    print("WARNING: _fallback_response intent return not matched")

# Step 4: Patch _fallback_response (search path) to include tts_url
old_search_return = """    if resolved:
        return AgentResponse(
            response_type="state_update",
            message="为你找到了一些歌曲。",
            actions=[{"type": "play_tracks", "tracks": resolved}],
        )"""

new_search_return = """    if resolved:
        tts_url = await tts_service.synthesize("为你找到了一些歌曲。")
        return AgentResponse(
            response_type="state_update",
            message="为你找到了一些歌曲。",
            tts_url=tts_url,
            actions=[{"type": "play_tracks", "tracks": resolved}],
        )"""

if old_search_return in content:
    content = content.replace(old_search_return, new_search_return)
    print("OK: patched _fallback_response search path with TTS")
else:
    print("WARNING: _fallback_response search return not matched")

# Write result
open(path, "w").write(content)
print("\nDone. Restart backend to apply.")
