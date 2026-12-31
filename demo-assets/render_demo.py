"""Code-render OrbitPay Guard demo frames (no browser needed).
Usage: python3 demo-assets/render_demo.py  -> PNG frames in demo-assets/
Then:  ffmpeg concat/xfade to orbitpay-demo.mp4 (see README demo section).
Frames mirror docs/index.html states; values are the real testnet demo values.
"""
from PIL import Image, ImageDraw, ImageFont
import os
W, H = 1280, 720
BG, CARD, LINE, TEXT, MUTED, OK, BAD, ACC = "#0b1020", "#141b33", "#26305a", "#eef1ff", "#9aa6d8", "#2ee6a8", "#ff6b81", "#7c9cff"
OUT = os.path.dirname(os.path.abspath(__file__))
def font(size, bold=False):
    for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]:
        if os.path.exists(p): return ImageFont.truetype(p, size)
    return ImageFont.load_default()
def base(title, tag):
    img = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(img)
    d.ellipse([820, -260, 1420, 240], fill="#23306e")
    d.text((64, 48), title, font=font(52, True), fill=TEXT)
    d.text((64, 118), tag, font=font(25), fill=MUTED)
    return img, d
def card(d, x, y, w, h):
    d.rounded_rectangle([x, y, x + w, y + h], 22, fill=CARD, outline=LINE, width=2)
def chip(d, x, y, text, color):
    f = font(23); tw = d.textlength(text, font=f)
    d.rounded_rectangle([x, y, x + tw + 34, y + 44], 22, outline=color, width=2)
    d.text((x + 17, y + 8), text, font=f, fill=color); return x + tw + 48

def frame_request(amount, memo, verdict, color, reasons, budget, fname):
    img, d = base("OrbitPay Guard", "AI agents pay on Stellar — inside a human-set budget, or not at all.")
    card(d, 64, 190, 540, 420); card(d, 640, 190, 576, 420)
    d.text((96, 224), "PAYMENT REQUEST", font=font(21, True), fill=MUTED)
    d.text((96, 272), f"Amount:  {amount} XLM", font=font(36, True), fill=TEXT)
    d.text((96, 332), f"Memo:  {memo}", font=font(28), fill=TEXT)
    d.text((96, 392), "Destination: allowlisted merchant", font=font(25), fill=MUTED)
    d.text((96, 440), "Per-tx cap 5 XLM · Daily cap 20 XLM", font=font(25), fill=MUTED)
    d.text((96, 520), "Policy evaluated BEFORE signing", font=font(25, True), fill=ACC)
    d.text((672, 224), verdict, font=font(38, True), fill=color)
    x = 672
    for r in reasons: x = chip(d, x, 300, r, color)
    d.text((672, 392), "Daily budget used", font=font(23), fill=MUTED)
    d.rounded_rectangle([672, 432, 1184, 458], 13, fill="#0d1430", outline=LINE, width=2)
    d.rounded_rectangle([672, 432, 672 + int(512 * budget / 20), 458], 13, fill=OK)
    d.text((672, 478), f"{budget} / 20 XLM spent today", font=font(25), fill=TEXT)
    d.text((672, 540), "Denials never consume budget.", font=font(23), fill=MUTED)
    img.save(os.path.join(OUT, fname)); print(fname)

frame_request("999", "invoice 42", "DENIED", BAD,
              ["exceeds_per_tx_cap", "exceeds_daily_cap"], 0, "frame-denied.png")
frame_request("1.5", "orbitpay demo", "APPROVED", OK,
              ["approved"], 1.5, "orbitpay-ui.png")

img, d = base("Live Stellar testnet proof", "Real transaction, verified on Horizon. No mainnet, no real funds.")
card(d, 64, 210, 1152, 380)
lines = [("Transaction", "c6062ff160d3b3c380e825cc47f15490b991843e0b697da14c25f07b7eb35a0e"),
         ("Ledger / amount", "6535584 · 1.5 XLM · memo: orbitpay demo"),
         ("Horizon", "successful: true"),
         ("Repo", "github.com/StrongerMa69/orbitpay-guard"),
         ("Try it", "docs/index.html — interactive policy demo, no install")]
y = 256
for k, v in lines:
    d.text((104, y), k, font=font(25, True), fill=ACC)
    d.text((104, y + 38), v, font=font(24), fill=TEXT); y += 86
img.save(os.path.join(OUT, "frame-proof.png")); print("frame-proof.png")
