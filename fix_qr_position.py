import sys

with open('/root/claudio-fm/pwa/index.html', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find the qr-modal-overlay block (lines 2632+)
overlay_start = None
overlay_end = None
for i, line in enumerate(lines):
    if '<div class="qr-modal-overlay" id="qrOverlay">' in line:
        overlay_start = i
    if overlay_start is not None and i > overlay_start and '</div>' in line and overlay_end is None:
        # Count div depth
        pass

# Extract the overlay block (from overlay_start to end before </body>)
overlay_lines = []
if overlay_start is not None:
    # Grab from overlay_start until we close it (it's a small block)
    depth = 0
    for i in range(overlay_start, len(lines)):
        overlay_lines.append(lines[i])
        depth += lines[i].count('<div') - lines[i].count('</div')
        if depth <= 0 and i > overlay_start:
            overlay_end = i
            break

if overlay_start is None or overlay_end is None:
    print("ERROR: could not find overlay block")
    sys.exit(1)

# Remove the overlay from its current position
new_lines = lines[:overlay_start] + lines[overlay_end+1:]

# Find the main <script> tag (line ~1163) - the one with the big app logic
script_line = None
for i, line in enumerate(new_lines):
    if '<script>' in line and i > 1100:
        script_line = i
        break

if script_line is None:
    print("ERROR: could not find <script> tag")
    sys.exit(1)

# Insert overlay just before the <script> tag
final_lines = new_lines[:script_line] + overlay_lines + ['\n'] + new_lines[script_line:]

with open('/root/claudio-fm/pwa/index.html', 'w', encoding='utf-8') as f:
    f.writelines(final_lines)

print("OK: moved QR overlay before script tag")
