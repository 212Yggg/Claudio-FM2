"""Fix audio playback: add unlock on first user interaction"""

path = "/root/music-radio/frontend/src/app/page.tsx"
content = open(path).read()

unlock_code = '''
  // Unlock audio on first user interaction (browser autoplay policy)
  useEffect(() => {
    const silentDataUri = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA=";
    let unlocked = false;
    const unlock = () => {
      if (unlocked) return;
      unlocked = true;
      if (audioRef.current) {
        audioRef.current.src = silentDataUri;
        audioRef.current.play().then(() => { audioRef.current.pause(); audioRef.current.currentTime = 0; audioRef.current.src = ""; }).catch(() => {});
      }
      if (ttsAudioRef.current) {
        ttsAudioRef.current.src = silentDataUri;
        ttsAudioRef.current.play().then(() => { ttsAudioRef.current.pause(); ttsAudioRef.current.currentTime = 0; ttsAudioRef.current.src = ""; }).catch(() => {});
      }
      document.removeEventListener("click", unlock);
      document.removeEventListener("touchstart", unlock);
    };
    document.addEventListener("click", unlock);
    document.addEventListener("touchstart", unlock);
    return () => {
      document.removeEventListener("click", unlock);
      document.removeEventListener("touchstart", unlock);
    };
  }, []);
'''

anchor = '  const chatEndRef = useRef<HTMLDivElement | null>(null);'
if anchor in content:
    content = content.replace(anchor, anchor + "\n" + unlock_code)
    print("OK: added audio unlock on first interaction")
else:
    print("ERROR: anchor not found")

open(path, "w").write(content)
