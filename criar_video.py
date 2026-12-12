"""
criar_video.py - Pipeline completo do Canal de Curiosidades (etapa 3)

Com UM comando, faz tudo:
    1. Claude escolhe um tema inédito e escreve o roteiro
    2. ElevenLabs gera a voz
    3. Claude desenha cada cena (SVG) e o programa converte em imagem
    4. montador.py junta tudo e cria o vídeo com legenda

Resultado: videos/NNN_tema/video_final.mp4  (para você revisar e postar)

Uso:
    python criar_video.py                      # tema sugerido automaticamente
    python criar_video.py --tema "Por que o céu é azul"
    python criar_video.py --pasta videos/001_tema   # retoma um vídeo que parou no meio
                                                    # (não refaz o que já existe, não gasta de novo)

Antes de rodar (uma vez só):
    pip install anthropic requests pymupdf faster-whisper
    Windows:  setx ANTHROPIC_API_KEY "..."   e   setx ELEVENLABS_API_KEY "..."
              (feche e abra o terminal depois)

Os três arquivos (gerador_roteiro.py, montador.py e este) devem ficar na mesma pasta.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# ----------------------------- CONFIGURAÇÕES ------------------------------
VOZ_ID = "21m00Tcm4TlvDq8ikWAM"   # TROQUE pelo ID da voz que você escolher no ElevenLabs
MODELO_VOZ = "eleven_multilingual_v2"
LARGURA, ALTURA = 1080, 1920
DESENHOS_EM_PARALELO = 3          # quantas cenas o Claude desenha ao mesmo tempo
TENTATIVAS_DESENHO = 3

ESTILO = """Você é ilustrador de um canal de curiosidades no TikTok. Desenhe UMA cena em SVG.

ESTILO FIXO DO CANAL:
- Ilustração 2D plana (flat), fofa, com formas simples e arredondadas.
- Personagens e objetos com contorno escuro fino (stroke) e cores vibrantes.
- Paleta de 5 a 7 cores. Fundo com cor sólida ou faixas de cor sobrepostas (sem degradê).
- Composição vertical: elemento principal no centro, entre y=300 e y=1250.
  A parte de baixo (y > 1350) é só fundo/chão, porque ali aparece a legenda.
- Detalhes extras simples (bolhas, estrelas, nuvens, plantas) para dar vida ao fundo.

REGRAS TÉCNICAS (obrigatórias):
- Tela exatamente 1080x1920: <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920" width="1080" height="1920">
- Use SOMENTE: rect, circle, ellipse, polygon, polyline, line, path, g.
- Atributos permitidos: fill, stroke, stroke-width, stroke-linecap, stroke-linejoin,
  opacity, fill-opacity, transform, e os de geometria de cada forma.
- PROIBIDO: gradientes, filter, text, image, style, clipPath, mask, use, pattern, script.
- Nenhum texto escrito na imagem.
- Responda SOMENTE com o código SVG, sem explicações e sem markdown."""
# --------------------------------------------------------------------------

PROIBIDO = ("lineargradient", "radialgradient", "<filter", "<text", "<image", "<style",
            "<clippath", "<mask", "<use", "<pattern", "<foreignobject", "<script")


def checar_chaves():
    faltando = [k for k in ("ANTHROPIC_API_KEY", "ELEVENLABS_API_KEY") if not os.environ.get(k)]
    if faltando:
        sys.exit(f"Faltam as chaves: {', '.join(faltando)}. Veja as instruções no topo do arquivo.")


checar_chaves()

import requests  # noqa: E402

try:
    import pymupdf  # noqa: E402
except ImportError:  # versões antigas do PyMuPDF
    import fitz as pymupdf  # noqa: E402

import gerador_roteiro as gr  # noqa: E402

gr.PASTA_SAIDAS = gr.PASTA / "videos"   # os vídeos ficam em videos/NNN_tema


# ------------------------------- VOZ --------------------------------------
def gerar_voz(texto: str, destino: Path) -> None:
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{VOZ_ID}",
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"], "Content-Type": "application/json"},
        json={"text": texto, "model_id": MODELO_VOZ},
        timeout=180,
    )
    if r.status_code != 200:
        sys.exit(f"ElevenLabs deu erro {r.status_code}: {r.text[:300]}")
    destino.write_bytes(r.content)


# ------------------------------ DESENHO -----------------------------------
def extrair_svg(texto: str):
    m = re.search(r"<svg.*?</svg>", texto, flags=re.S | re.I)
    return m.group(0) if m else None


def validar_svg(svg: str) -> str:
    """Devolve '' se o SVG está ok, ou o motivo da recusa."""
    baixo = svg.lower()
    for p in PROIBIDO:
        if p in baixo:
            return f"contém item proibido: {p}"
    try:
        ET.fromstring(svg)
    except ET.ParseError as e:
        return f"XML inválido: {e}"
    return ""


def padronizar_svg(svg: str) -> str:
    """Garante tamanho 1080x1920 e o namespace do SVG."""
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    raiz = ET.fromstring(svg)
    raiz.set("width", str(LARGURA))
    raiz.set("height", str(ALTURA))
    raiz.set("viewBox", f"0 0 {LARGURA} {ALTURA}")
    texto = ET.tostring(raiz, encoding="unicode")
    if "xmlns=" not in texto[:300]:
        texto = texto.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
    return texto


def desenhar_cena(cena: dict, tema: str) -> str:
    pedido = (
        f"{ESTILO}\n\nTema do vídeo: {tema}\n"
        f"Texto falado nesta cena: {cena['texto']}\n"
        f"Ideia visual: {cena.get('imagem_prompt', '')}\n\nDesenhe esta cena."
    )
    erro = ""
    for _ in range(TENTATIVAS_DESENHO):
        extra = f"\n\nATENÇÃO: a versão anterior foi recusada ({erro}). Corrija." if erro else ""
        resp = gr.cliente.messages.create(
            model=gr.MODELO, max_tokens=6000,
            messages=[{"role": "user", "content": pedido + extra}],
        )
        texto = "".join(b.text for b in resp.content if b.type == "text")
        svg = extrair_svg(texto)
        if not svg:
            erro = "a resposta não tinha um SVG"
            continue
        erro = validar_svg(svg)
        if not erro:
            return padronizar_svg(svg)
    raise RuntimeError(f"Cena {cena['n']}: o Claude não conseguiu um SVG válido ({erro}).")


def svg_para_png(svg: str, destino: Path) -> None:
    doc = pymupdf.open(stream=svg.encode("utf-8"), filetype="svg")
    pagina = doc[0]
    zoom = LARGURA / pagina.rect.width
    pix = pagina.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    pix.save(str(destino))


def criar_imagem(cena: dict, tema: str, pasta_img: Path) -> str:
    n = cena["n"]
    png, svg_arq = pasta_img / f"{n:02d}.png", pasta_img / f"{n:02d}.svg"
    if png.exists():
        return f"  Cena {n}: já existe, pulando."
    svg = desenhar_cena(cena, tema)
    svg_arq.write_text(svg, encoding="utf-8")
    svg_para_png(svg, png)
    return f"  Cena {n}: desenhada."


# ------------------------------- MAIN -------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--tema", help="tema manual (senão o Claude sugere um inédito)")
    ap.add_argument("--pasta", help="retomar um vídeo existente, ex.: videos/001_tema")
    args = ap.parse_args(argv)

    # 1. Roteiro
    if args.pasta:
        pasta = Path(args.pasta).resolve()
        roteiro = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))
        print(f"Retomando: {pasta.name}")
    else:
        historico = gr.carregar_historico()
        if args.tema:
            tema, categoria = args.tema, "manual"
        else:
            s = gr.sugerir_tema(historico)
            tema, categoria = s["tema"], s["categoria"]
        print(f"Tema: {tema}  [{categoria}]")
        roteiro = gr.gerar_roteiro(tema, categoria)
        pasta = gr.salvar_roteiro(roteiro, historico).parent
        print(f"Roteiro pronto ({roteiro['total_palavras']} palavras). Pasta: {pasta}")

    # 2. Voz
    audio = pasta / "audio.mp3"
    if audio.exists():
        print("Voz: já existe, pulando.")
    else:
        print("Gerando a voz...")
        gerar_voz(" ".join(c["texto"] for c in roteiro["cenas"]), audio)

    # 3. Imagens
    pasta_img = pasta / "imagens"
    pasta_img.mkdir(exist_ok=True)
    print(f"Desenhando {len(roteiro['cenas'])} cenas...")
    with ThreadPoolExecutor(max_workers=DESENHOS_EM_PARALELO) as ex:
        for msg in ex.map(lambda c: criar_imagem(c, roteiro["tema"], pasta_img), roteiro["cenas"]):
            print(msg)

    # 4. Montagem
    print("Montando o vídeo...")
    montador = Path(__file__).parent / "montador.py"
    subprocess.run([sys.executable, str(montador), str(pasta)], check=True)

    print(f"\nVídeo pronto para revisar: {pasta / 'video_final.mp4'}")
    print(f"Legenda para postar: {roteiro.get('legenda_tiktok', '')}")


if __name__ == "__main__":
    main()
