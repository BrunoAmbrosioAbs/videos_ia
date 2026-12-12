"""
Gerador de roteiros - Canal de Curiosidades (etapa 1)

O que faz:
  1. Escolhe a categoria menos usada até agora.
  2. Pede ao Claude um tema INÉDITO (conferindo o histórico).
  3. Pede ao Claude o roteiro em cenas (texto + prompt de imagem).
  4. Salva em saidas/NNN_tema/roteiro.json e atualiza historico.json.

Como usar:
  pip install anthropic
  (Windows)  setx ANTHROPIC_API_KEY "sua-chave"   -> feche e abra o terminal
  (Mac/Linux) export ANTHROPIC_API_KEY="sua-chave"
  python gerador_roteiro.py
  python gerador_roteiro.py --tema "Por que o céu é azul"   (tema manual, opcional)
"""

import argparse
import json
import re
import unicodedata
from datetime import date
from pathlib import Path

import anthropic

# ----------------------------- CONFIGURAÇÕES ------------------------------
MODELO = "claude-sonnet-5-5"      # troque aqui se quiser outro modelo
PALAVRAS_MIN = 90                 # ~30s de fala
PALAVRAS_MAX = 140                # ~50s de fala
CATEGORIAS = [
    "corpo humano",
    "espaço",
    "animais",
    "oceano",
    "história",
    "ciência do dia a dia",
    "tecnologia",
    "geografia e países",
    "alimentos",
    "mente e comportamento",
]
PASTA = Path(__file__).parent
ARQ_HISTORICO = PASTA / "historico.json"
PASTA_SAIDAS = PASTA / "saidas"
MAX_TENTATIVAS_TEMA = 4
# --------------------------------------------------------------------------

cliente = anthropic.Anthropic()  # lê ANTHROPIC_API_KEY do ambiente


def normalizar(texto: str) -> str:
    """Minúsculas, sem acento e sem pontuação, para comparar temas."""
    t = unicodedata.normalize("NFKD", texto)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]", "", t.lower()).strip()


def carregar_historico() -> list:
    if ARQ_HISTORICO.exists():
        return json.loads(ARQ_HISTORICO.read_text(encoding="utf-8"))
    return []


def salvar_historico(historico: list) -> None:
    ARQ_HISTORICO.write_text(
        json.dumps(historico, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def escolher_categoria(historico: list) -> str:
    """Pega a categoria que apareceu menos vezes (evita 10 vídeos iguais seguidos)."""
    uso = {c: 0 for c in CATEGORIAS}
    for item in historico:
        if item.get("categoria") in uso:
            uso[item["categoria"]] += 1
    return min(uso, key=uso.get)


def pedir_json(prompt: str, max_tokens: int = 1500) -> dict:
    """Chama o Claude e devolve a resposta já convertida em dicionário."""
    resp = cliente.messages.create(
        model=MODELO,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
    )
    texto = "".join(b.text for b in resp.content if b.type == "text")
    texto = re.sub(r"^```(?:json)?|```$", "", texto.strip(), flags=re.M).strip()
    return json.loads(texto)


def sugerir_tema(historico: list) -> dict:
    """Pede um tema inédito. Se vier repetido, tenta de novo."""
    categoria = escolher_categoria(historico)
    usados = [h["tema"] for h in historico]
    usados_norm = {normalizar(t) for t in usados}
    recusados = []

    for _ in range(MAX_TENTATIVAS_TEMA):
        prompt = f"""Você cria temas para um canal de curiosidades no TikTok (português do Brasil).

Categoria desta vez: {categoria}

Temas JÁ USADOS (não repita nenhum, nem assuntos muito parecidos):
{json.dumps(usados + recusados, ensure_ascii=False)}

Sugira UM tema novo, específico e curioso (que dê vontade de assistir),
baseado em fato bem estabelecido e verificável.
Responda SOMENTE com JSON, sem texto extra:
{{"categoria": "{categoria}", "tema": "..."}}"""
        sugestao = pedir_json(prompt, max_tokens=300)
        if normalizar(sugestao["tema"]) not in usados_norm:
            return sugestao
        recusados.append(sugestao["tema"])

    raise RuntimeError("Não consegui um tema inédito. Verifique o historico.json.")


def gerar_roteiro(tema: str, categoria: str) -> dict:
    prompt = f"""Escreva o roteiro de um vídeo vertical de TikTok (português do Brasil)
para um canal de curiosidades.

Tema: {tema}
Categoria: {categoria}

Regras:
- Total de {PALAVRAS_MIN} a {PALAVRAS_MAX} palavras somando o texto de todas as cenas.
- Cena 1 é um GANCHO forte (pergunta ou fato surpreendente), até 15 palavras.
- De 5 a 8 cenas no total; a última é um fechamento curto que convida a seguir o canal.
- Frases curtas, linguagem simples e natural para ser falada em voz alta.
- Use apenas fatos bem estabelecidos. Se houver número ou dado que vale conferir,
  liste em "para_checar".
- Para cada cena, escreva "imagem_prompt" em inglês: descrição visual simples,
  estilo ilustração 2D colorida, sem texto escrito na imagem e sem pessoas reais.

Responda SOMENTE com JSON neste formato:
{{
  "titulo": "título curto do vídeo",
  "legenda_tiktok": "texto curto para a postagem com 3 hashtags",
  "cenas": [
    {{"n": 1, "texto": "...", "imagem_prompt": "..."}}
  ],
  "para_checar": ["..."]
}}"""
    roteiro = pedir_json(prompt, max_tokens=2000)
    roteiro["tema"] = tema
    roteiro["categoria"] = categoria
    roteiro["total_palavras"] = sum(len(c["texto"].split()) for c in roteiro["cenas"])
    return roteiro


def slug(texto: str) -> str:
    return re.sub(r"\s+", "_", normalizar(texto))[:40]


def salvar_roteiro(roteiro: dict, historico: list) -> Path:
    numero = len(historico) + 1
    pasta = PASTA_SAIDAS / f"{numero:03d}_{slug(roteiro['tema'])}"
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / "roteiro.json"
    arq.write_text(json.dumps(roteiro, ensure_ascii=False, indent=2), encoding="utf-8")

    historico.append(
        {
            "tema": roteiro["tema"],
            "categoria": roteiro["categoria"],
            "data": date.today().isoformat(),
        }
    )
    salvar_historico(historico)
    return arq


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tema", help="usar um tema manual em vez de sugerir")
    args = ap.parse_args()

    historico = carregar_historico()

    if args.tema:
        tema, categoria = args.tema, "manual"
    else:
        sugestao = sugerir_tema(historico)
        tema, categoria = sugestao["tema"], sugestao["categoria"]
    print(f"Tema: {tema}  [{categoria}]")

    roteiro = gerar_roteiro(tema, categoria)
    caminho = salvar_roteiro(roteiro, historico)

    print(f"Roteiro salvo em: {caminho}")
    print(f"Palavras: {roteiro['total_palavras']}\n")
    for cena in roteiro["cenas"]:
        print(f"  {cena['n']}. {cena['texto']}")
    if roteiro.get("para_checar"):
        print("\nConferir antes de postar:", "; ".join(roteiro["para_checar"]))


if __name__ == "__main__":
    main()
