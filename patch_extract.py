import re

content = open("/root/music-radio/backend/app/agent/orchestrator.py").read()

# Add extract_keywords function before _INTENT_MESSAGES
extract_fn = '''
def _extract_search_query(message: str) -> str:
    """Extract meaningful search keywords from natural language requests."""
    msg = message.strip()
    prefixes = [
        r"^(来点|播放|放|听|我想听|给我来|给我放|帮我放|帮我找|推荐|来首|来一首|搜索|找)",
        r"^(play|search|find|recommend)\\s+",
    ]
    for p in prefixes:
        msg = re.sub(p, "", msg)
    suffixes = [
        r"(的歌|的音乐|的曲子|的专辑|吧|呗|好吗|可以吗|行吗)$",
    ]
    for s in suffixes:
        msg = re.sub(s, "", msg)
    return msg.strip() or message.strip()

'''

# Insert before _INTENT_MESSAGES
content = content.replace(
    "_INTENT_MESSAGES = {",
    extract_fn + "_INTENT_MESSAGES = {"
)

# Fix intent path
content = content.replace(
    "        if intent:\n            query = message\n            tracks = await ncm.search(query, limit=5)",
    "        if intent:\n            query = _extract_search_query(message)\n            tracks = await ncm.search(query, limit=5)"
)

# Fix fallback path
old_fallback = "        tracks = await ncm.search(message, limit=5)"
new_fallback = "        query = _extract_search_query(message)\n        tracks = await ncm.search(query, limit=5)"
content = content.replace(old_fallback, new_fallback, 1)

open("/root/music-radio/backend/app/agent/orchestrator.py", "w").write(content)
print("Patched successfully")
