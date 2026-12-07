"""Draw the Fable app icon and turn it into an .icns file."""

import subprocess
from pathlib import Path

import skia

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "build"
ICONSET = SAIDA / "Fable.iconset"
TAMANHO = 1024


def desenhar(caminho):
    superficie = skia.Surface(TAMANHO, TAMANHO)
    canvas = superficie.getCanvas()
    canvas.clear(skia.ColorTRANSPARENT)

    margem = 54
    raio = 196
    area = skia.Rect.MakeXYWH(margem, margem, TAMANHO - 2 * margem, TAMANHO - 2 * margem)
    sombra = skia.Paint(AntiAlias=True, Color=skia.Color(0, 0, 0, 90))
    sombra.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 26))
    canvas.drawRRect(skia.RRect.MakeRectXY(area.makeOffset(0, 14), raio, raio), sombra)

    gradiente = skia.GradientShader.MakeLinear(
        points=[(margem, margem), (TAMANHO - margem, TAMANHO - margem)],
        colors=[skia.Color(248, 204, 120), skia.Color(233, 163, 60), skia.Color(201, 126, 34)],
        positions=[0.0, 0.58, 1.0],
    )
    fundo = skia.Paint(AntiAlias=True, Shader=gradiente)
    canvas.drawRRect(skia.RRect.MakeRectXY(area, raio, raio), fundo)

    brilho = skia.Paint(AntiAlias=True, Color=skia.Color(255, 255, 255, 46))
    brilho.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 40))
    canvas.drawRRect(
        skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(120, 96, 620, 300), 150, 150), brilho
    )

    fonte = skia.Typeface.MakeFromFile(str(RAIZ / "renderer" / "fonts" / "PermanentMarker-Regular.ttf"))
    letra = skia.Font(fonte, 600)
    texto = "F"
    largura = letra.measureText(texto)
    tinta = skia.Paint(AntiAlias=True, Color=skia.Color(32, 21, 9))
    canvas.drawString(texto, (TAMANHO - largura) / 2 - 34, 710, letra, tinta)

    brilho_ponto = skia.Paint(AntiAlias=True, Color=skia.Color(255, 246, 220, 190))
    canvas.drawCircle(742, 268, 17, brilho_ponto)
    canvas.drawCircle(792, 226, 9, brilho_ponto)

    superficie.makeImageSnapshot().save(str(caminho), skia.kPNG)


def main():
    ICONSET.mkdir(parents=True, exist_ok=True)
    grande = SAIDA / "icon-1024.png"
    desenhar(grande)
    for base in (16, 32, 128, 256, 512):
        subprocess.run(["sips", "-z", str(base), str(base), str(grande),
                        "--out", str(ICONSET / f"icon_{base}x{base}.png")],
                       check=True, capture_output=True)
        subprocess.run(["sips", "-z", str(base * 2), str(base * 2), str(grande),
                        "--out", str(ICONSET / f"icon_{base}x{base}@2x.png")],
                       check=True, capture_output=True)
    subprocess.run(["iconutil", "-c", "icns", str(ICONSET), "-o", str(SAIDA / "Fable.icns")], check=True)
    print(SAIDA / "Fable.icns")


if __name__ == "__main__":
    main()
