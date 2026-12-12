from collections import deque
from pathlib import Path
import struct
import zlib
from PIL import Image

root = Path(__file__).resolve().parent.parent
src_swf = (root / "assets/buildingsprites/estatuaRey.swf").read_bytes()
body = zlib.decompress(src_swf[8:]) if src_swf[:3] == b"CWS" else src_swf[8:]
rect_bytes = (5 + 4 * (body[0] >> 3) + 7) // 8
header_prefix = body[:rect_bytes + 4]

tags = []
pos = rect_bytes + 4
while pos < len(body):
    hdr, = struct.unpack_from("<H", body, pos); pos += 2
    kind, length = hdr >> 6, hdr & 63
    if length == 63:
        length, = struct.unpack_from("<I", body, pos); pos += 4
    data = body[pos:pos+length]; pos += length
    tags.append((kind, data))
    if kind == 0:
        break

# Analizar bitmap original (Tag 36) para respetar ancho, alto y base del pedestal
t36 = next(d for k, d in tags if k == 36)
char_id, fmt, bw, bh = struct.unpack_from("<HBHH", t36, 0)
assert fmt == 5, f"Formato inesperado en Tag 36: {fmt}"
orig_argb = zlib.decompress(t36[7:])
xs, ys = [], []
for y in range(bh):
    row_off = y * bw * 4
    for x in range(bw):
        if orig_argb[row_off + x * 4] > 20:
            xs.append(x)
            ys.append(y)
orig_cx = (min(xs) + max(xs)) / 2.0
orig_bottom = max(ys)
orig_h = max(ys) - min(ys) + 1
print(f"Base estatuaRey.swf: bitmap={bw}x{bh}, cx={orig_cx:.1f}, bottom={orig_bottom}, h={orig_h}")

def image_to_lossless2(img_path):
    im = Image.open(img_path).convert("RGBA")
    iw, ih = im.size
    px = im.load()
    corners = [px[0, 0][:3], px[iw - 1, 0][:3], px[0, ih - 1][:3], px[iw - 1, ih - 1][:3]]
    bg_r = sum(c[0] for c in corners) // 4
    bg_g = sum(c[1] for c in corners) // 4
    bg_b = sum(c[2] for c in corners) // 4

    def is_bg(x, y):
        r, g, b, _ = px[x, y]
        dist = abs(r - bg_r) + abs(g - bg_g) + abs(b - bg_b)
        return dist < 80 or (b >= r - 6 and min(r, g, b) > 188)

    visited = bytearray(iw * ih)
    q = deque()
    for x in range(iw):
        for y in (0, ih - 1):
            if is_bg(x, y) and not visited[y * iw + x]:
                visited[y * iw + x] = 1
                q.append((x, y))
    for y in range(ih):
        for x in (0, iw - 1):
            if is_bg(x, y) and not visited[y * iw + x]:
                visited[y * iw + x] = 1
                q.append((x, y))

    while q:
        cx, cy = q.popleft()
        px[cx, cy] = (0, 0, 0, 0)
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < iw and 0 <= ny < ih:
                idx = ny * iw + nx
                if not visited[idx] and is_bg(nx, ny):
                    visited[idx] = 1
                    q.append((nx, ny))

    bbox = im.getbbox()
    cropped = im.crop(bbox)
    cw, ch = cropped.size
    scale = min(orig_h / ch, (bw - 4) / cw)
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))
    resized = cropped.resize((nw, nh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    paste_x = max(0, min(bw - nw, int(round(orig_cx - nw / 2.0))))
    paste_y = max(0, min(bh - nh, int(round(orig_bottom - nh + 1))))
    canvas.paste(resized, (paste_x, paste_y))

    out = bytearray(bw * bh * 4)
    cpx = canvas.load()
    i = 0
    for y in range(bh):
        for x in range(bw):
            r, g, b, a = cpx[x, y]
            if a == 0:
                i += 4
            else:
                out[i] = a
                out[i + 1] = (r * a + 127) // 255
                out[i + 2] = (g * a + 127) // 255
                out[i + 3] = (b * a + 127) // 255
                i += 4
    return struct.pack("<HBHH", char_id, 5, bw, bh) + zlib.compress(bytes(out), 9)

def build_swf(class_name, img_path, out_path):
    new_t36 = image_to_lossless2(img_path)
    res = bytearray(header_prefix)
    for kind, data in tags:
        if kind == 36:
            data = new_t36
        elif kind == 82:
            assert data.count(b"\x0aestatuaRey") == 1
            data = data.replace(b"\x0aestatuaRey", bytes([len(class_name)]) + class_name.encode("ascii"))
        elif kind == 76:
            assert data.count(b"estatuaRey\x00") == 1
            data = data.replace(b"estatuaRey\x00", class_name.encode("ascii") + b"\x00")
        res += struct.pack("<HI", (kind << 6) | 63, len(data)) + data
    swf = b"CWS" + src_swf[3:4] + struct.pack("<I", len(res) + 8) + zlib.compress(bytes(res), 9)
    out_path.write_bytes(swf)
    print(f"Generado {out_path.name}: {len(swf)} bytes (clase={class_name})")

build_swf("estatuaCr7", "/tmp/cr7_src.jpg", root / "assets/buildingsprites/estatuaCr7.swf")
build_swf("estatuaMessi", "/tmp/messi_src.jpg", root / "assets/buildingsprites/estatuaMessi.swf")
