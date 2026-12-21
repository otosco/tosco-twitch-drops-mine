"""Gera o ícone do Tosco Twitch Drops Mine (assets/icon.ico + icon.png). Uso: python packaging/make_icon.py"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

S = 1024
def build() -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    # fundo: quadrado arredondado com gradiente roxo
    g = Image.new("RGBA", (S, S))
    px = g.load()
    for y in range(S):
        for x in range(S):
            t = (x * 0.35 + y * 0.65) / S
            px[x, y] = (int(150 - 70 * t), int(70 - 40 * t), int(255 - 55 * t), 255)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((24, 24, S - 24, S - 24), radius=230, fill=255)
    img.paste(g, (0, 0), mask)
    # brilho superior
    gl = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(gl).ellipse((-200, -520, S + 200, 460), fill=(255, 255, 255, 38))
    gl.putalpha(Image.composite(gl.getchannel("A"), Image.new("L", (S, S), 0), mask))
    img = Image.alpha_composite(img, gl)
    # sombra + diamante (a "gota" de drop)
    cx, cy = S // 2, S // 2 + 10
    def dia(k, dy=0):
        return [(cx, cy - 330 * k + dy), (cx + 270 * k, cy - 40 * k + dy), (cx, cy + 340 * k + dy), (cx - 270 * k, cy - 40 * k + dy)]
    sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(sh).polygon(dia(1, 28), fill=(20, 0, 60, 150))
    img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(26)))
    d = ImageDraw.Draw(img)
    d.polygon(dia(1), fill=(255, 255, 255, 255))
    top, left, right, bot = (cx, cy - 330), (cx - 270, cy - 40), (cx + 270, cy - 40), (cx, cy + 340)
    mid = (cx, cy - 40)
    d.polygon([left, mid, bot], fill=(214, 190, 255, 255))      # faceta esquerda-baixo
    d.polygon([right, mid, bot], fill=(176, 140, 255, 255))     # faceta direita-baixo
    d.polygon([top, left, mid], fill=(245, 238, 255, 255))      # faceta esquerda-cima
    d.polygon([top, right, mid], fill=(228, 214, 255, 255))     # faceta direita-cima
    # picareta (mineração): cabo diagonal discreto atrás do canto inferior direito
    d.line([(700, 760), (870, 930)], fill=(255, 255, 255, 235), width=46)
    d.arc((620, 640, 960, 980), 200, 290, fill=(255, 255, 255, 235), width=46)
    return img

if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "assets"
    out.mkdir(exist_ok=True)
    im = build()
    im.resize((512, 512), Image.LANCZOS).save(out / "icon.png")
    im.save(out / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("ok", out)
