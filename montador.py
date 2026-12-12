"""
Montador de vídeo - Canal de Curiosidades (etapa 2)

Entrada (uma pasta por vídeo, ex.: videos/001_oceano):
    roteiro.json     -> o JSON que o Claude gerou
    audio.mp3        -> a voz inteira baixada do ElevenLabs (mp3, wav ou m4a)
    imagens/         -> uma imagem por cena, em ordem (01.png, 02.png, ...)
    musica.mp3       -> (opcional) música de fundo

Saída (na mesma pasta):
    video_final.mp4  -> vídeo vertical 1080x1920 com legenda
    tempos.json      -> tempos de cada cena e palavra (você pode editar!)
    legenda.ass      -> arquivo de legenda

Uso:
    python montador.py videos/001_oceano
    python montador.py videos/001_oceano --refazer-tempos

Para ajustar: edite o tempo das cenas em tempos.json (ou o texto no
roteiro.json) e rode de novo SEM --refazer-tempos. Ele reaproveita os tempos
e só remonta o vídeo.

Requisitos: Python, FFmpeg no PATH e (recomendado) faster-whisper.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

# ----------------------------- CONFIGURAÇÕES ------------------------------
LARGURA, ALTURA, FPS = 1080, 1920, 30
MODELO_WHISPER = "small"          # "base" é mais leve; "small" erra menos
PALAVRAS_POR_LEGENDA = 3          # quantas palavras aparecem juntas
FONTE = "Arial"
TAMANHO_FONTE = 84
MARGEM_INFERIOR = 380             # distância da legenda até a borda de baixo
ZOOM = 0.12                       # intensidade do zoom lento nas imagens
VOLUME_MUSICA = 0.08              # 0.08 = bem baixinho, sem cobrir a voz
CAUDA_FINAL = 0.4                 # segundos extras no fim do vídeo
EXT_AUDIO = {".mp3", ".wav", ".m4a", ".ogg"}
EXT_IMAGEM = {".png", ".jpg", ".jpeg", ".webp"}
# --------------------------------------------------------------------------


def rodar(cmd, pasta):
    r = subprocess.run(
        cmd, cwd=pasta, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if r.returncode != 0:
        print("\nErro ao rodar:", " ".join(str(c) for c in cmd[:3]), "...")
        print(r.stderr[-1500:])
        sys.exit(1)
    return r.stdout


def duracao(arquivo: Path) -> float:
    out = rodar(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", arquivo.name],
        arquivo.parent,
    )
    return float(out.strip())


def ordem_natural(p: Path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]


# ------------------------------- TEMPOS -----------------------------------
def palavras_do_roteiro(roteiro: dict):
    """Lista todas as palavras do roteiro, lembrando de qual cena cada uma é."""
    lista = []
    for i, cena in enumerate(roteiro["cenas"]):
        for w in cena["texto"].split():
            lista.append({"w": w, "cena": i})
    return lista


def tempos_whisper(audio: Path, modelo: str):
    """Devolve [(inicio, fim), ...] de cada palavra falada, ou None se falhar."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("Aviso: faster-whisper não instalado. Usando sincronia aproximada.")
        return None
    try:
        print(f"Transcrevendo o áudio (modelo '{modelo}')... na 1ª vez baixa o modelo.")
        m = WhisperModel(modelo, device="cpu", compute_type="int8")
        segs, _ = m.transcribe(str(audio), language="pt", word_timestamps=True)
        palavras = [(w.start, w.end) for s in segs for w in (s.words or [])]
        return palavras or None
    except Exception as e:  # noqa: BLE001
        print(f"Aviso: Whisper falhou ({e}). Usando sincronia aproximada.")
        return None


def calcular_tempos(roteiro: dict, audio: Path, modelo: str) -> dict:
    total = duracao(audio)
    pal = palavras_do_roteiro(roteiro)
    n = len(pal)
    falado = tempos_whisper(audio, modelo)

    if falado:
        # Cada palavra do roteiro ganha o tempo da palavra falada na mesma posição relativa.
        nw = len(falado)
        for i, p in enumerate(pal):
            j = min(nw - 1, round(i * nw / n))
            p["ini"] = falado[j][0]
        fim_fala = falado[-1][1]
    else:
        # Aproximação: divide o tempo total proporcionalmente ao tamanho das palavras.
        pesos = [len(p["w"]) + 1 for p in pal]
        soma, acum = sum(pesos), 0
        for p, peso in zip(pal, pesos):
            p["ini"] = total * 0.95 * acum / soma
            acum += peso
        fim_fala = total * 0.95

    for i, p in enumerate(pal):
        p["fim"] = pal[i + 1]["ini"] if i + 1 < n else fim_fala
        p["ini"], p["fim"] = round(p["ini"], 3), round(p["fim"], 3)

    # Cena começa na primeira palavra dela; a primeira cena começa em 0.
    cenas = []
    for i in range(len(roteiro["cenas"])):
        daqui = [p for p in pal if p["cena"] == i]
        ini = 0.0 if i == 0 else daqui[0]["ini"]
        cenas.append({"n": i + 1, "ini": round(ini, 3)})
    for i, c in enumerate(cenas):
        c["fim"] = cenas[i + 1]["ini"] if i + 1 < len(cenas) else round(total + CAUDA_FINAL, 3)

    return {"audio_duracao": round(total, 3), "cenas": cenas, "palavras": pal}


# ------------------------------- LEGENDA ----------------------------------
def tempo_ass(s: float) -> str:
    cs = round(s * 100)
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    seg, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{seg:02d}.{cs:02d}"


def gerar_ass(tempos: dict, destino: Path):
    pal = tempos["palavras"]
    linhas = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {LARGURA}",
        f"PlayResY: {ALTURA}",
        "",
        "[V4+ Styles]",
        "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,"
        "BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,"
        "BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
        f"Style: Default,{FONTE},{TAMANHO_FONTE},&H00FFFFFF,&H000000FF,&H00000000,"
        f"&H64000000,-1,0,0,0,100,100,0,0,1,8,2,2,60,60,{MARGEM_INFERIOR},1",
        "",
        "[Events]",
        "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text",
    ]
    for i in range(0, len(pal), PALAVRAS_POR_LEGENDA):
        grupo = pal[i:i + PALAVRAS_POR_LEGENDA]
        ini = grupo[0]["ini"]
        prox = pal[i + PALAVRAS_POR_LEGENDA]["ini"] if i + PALAVRAS_POR_LEGENDA < len(pal) else None
        fim = prox if prox is not None else grupo[-1]["fim"]
        texto = " ".join(g["w"] for g in grupo).replace("{", "").replace("}", "")
        linhas.append(f"Dialogue: 0,{tempo_ass(ini)},{tempo_ass(fim)},Default,,0,0,0,,{texto}")
    destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")


# ------------------------------- VÍDEO ------------------------------------
def montar(pasta: Path, roteiro: dict, tempos: dict, audio: Path, imagens: list, musica):
    temp = pasta / "_temp"
    if temp.exists():
        shutil.rmtree(temp)
    temp.mkdir()

    clipes = []
    for i, cena in enumerate(tempos["cenas"]):
        img = imagens[min(i, len(imagens) - 1)]
        frames = max(1, round((cena["fim"] - cena["ini"]) * FPS))
        # Alterna zoom para dentro e para fora, para o vídeo não ficar monótono.
        if i % 2 == 0:
            z = f"1+{ZOOM}*on/{frames}"
        else:
            z = f"{1 + ZOOM}-{ZOOM}*on/{frames}"
        filtro = (
            "scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
            f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d={frames}:s={LARGURA}x{ALTURA}:fps={FPS},format=yuv420p"
        )
        saida = f"_temp/cena_{i + 1:02d}.mp4"
        print(f"  Cena {i + 1}/{len(tempos['cenas'])} ({cena['fim'] - cena['ini']:.1f}s)")
        rodar(
            ["ffmpeg", "-y", "-i", img.relative_to(pasta).as_posix(), "-vf", filtro,
             "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "18", "-an", saida],
            pasta,
        )
        clipes.append(saida)

    lista = temp / "lista.txt"
    lista.write_text("".join(f"file 'cena_{i + 1:02d}.mp4'\n" for i in range(len(clipes))), encoding="utf-8")
    rodar(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "_temp/lista.txt",
           "-c", "copy", "_temp/video.mp4"], pasta)

    entradas = ["-i", "_temp/video.mp4", "-i", audio.name]
    if musica:
        entradas += ["-i", musica.name]
        audio_filtro = (
            f"[2:a]volume={VOLUME_MUSICA},aloop=loop=-1:size=2147483647[m];"
            "[1:a][m]amix=inputs=2:duration=first:dropout_transition=0,volume=2[a]"
        )
    else:
        audio_filtro = "[1:a]anull[a]"

    print("  Juntando legenda, voz e música...")
    rodar(
        ["ffmpeg", "-y", *entradas,
         "-filter_complex", f"[0:v]subtitles=legenda.ass[v];{audio_filtro}",
         "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "20", "-c:a", "aac", "-b:a", "192k", "-shortest", "video_final.mp4"],
        pasta,
    )
    shutil.rmtree(temp)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pasta", help="pasta do vídeo (com roteiro.json, áudio e imagens/)")
    ap.add_argument("--refazer-tempos", action="store_true",
                    help="recalcula os tempos (ignora o tempos.json existente)")
    ap.add_argument("--modelo", default=MODELO_WHISPER, help="modelo do Whisper")
    args = ap.parse_args()

    pasta = Path(args.pasta).resolve()
    if not shutil.which("ffmpeg"):
        sys.exit("FFmpeg não encontrado. No Windows: winget install Gyan.FFmpeg (e reabra o terminal).")

    arq_roteiro = pasta / "roteiro.json"
    if not arq_roteiro.exists():
        sys.exit(f"Não achei {arq_roteiro}")
    roteiro = json.loads(arq_roteiro.read_text(encoding="utf-8"))

    audios = [p for p in pasta.iterdir()
              if p.suffix.lower() in EXT_AUDIO and not p.stem.lower().startswith("musica")]
    if not audios:
        sys.exit("Coloque o áudio da voz (mp3, wav ou m4a) dentro da pasta.")
    audio = sorted(audios)[0]

    musicas = [p for p in pasta.iterdir()
               if p.suffix.lower() in EXT_AUDIO and p.stem.lower().startswith("musica")]
    musica = musicas[0] if musicas else None

    pasta_img = pasta / "imagens"
    imagens = sorted([p for p in pasta_img.glob("*") if p.suffix.lower() in EXT_IMAGEM],
                     key=ordem_natural) if pasta_img.exists() else []
    if not imagens:
        sys.exit("Coloque as imagens (01.png, 02.png...) dentro da subpasta 'imagens'.")

    n_cenas = len(roteiro["cenas"])
    if len(imagens) < n_cenas:
        print(f"Aviso: {len(imagens)} imagens para {n_cenas} cenas. A última será repetida.")
    elif len(imagens) > n_cenas:
        print(f"Aviso: {len(imagens)} imagens para {n_cenas} cenas. As extras serão ignoradas.")

    arq_tempos = pasta / "tempos.json"
    tempos = None
    if arq_tempos.exists() and not args.refazer_tempos:
        tempos = json.loads(arq_tempos.read_text(encoding="utf-8"))
        atuais = palavras_do_roteiro(roteiro)
        if len(tempos["cenas"]) != n_cenas or len(tempos["palavras"]) != len(atuais):
            print("O roteiro mudou de tamanho; recalculando tempos.")
            tempos = None
        else:
            # Mesmo número de palavras: só atualiza o texto da legenda (ex.: correção de typo).
            for antigo, novo in zip(tempos["palavras"], atuais):
                antigo["w"] = novo["w"]
            print("Usando tempos.json existente (use --refazer-tempos para recalcular).")
    if tempos is None:
        tempos = calcular_tempos(roteiro, audio, args.modelo)
        arq_tempos.write_text(json.dumps(tempos, ensure_ascii=False, indent=2), encoding="utf-8")

    gerar_ass(tempos, pasta / "legenda.ass")
    print("Montando o vídeo...")
    montar(pasta, roteiro, tempos, audio, imagens, musica)
    print(f"\nPronto! {pasta / 'video_final.mp4'}  ({duracao(pasta / 'video_final.mp4'):.1f}s)")
    if roteiro.get("para_checar"):
        print("Confira antes de postar:", "; ".join(roteiro["para_checar"]))


if __name__ == "__main__":
    main()
