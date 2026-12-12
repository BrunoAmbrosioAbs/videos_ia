# Canal de Curiosidades: gerador automático de vídeos

Com **um comando**, o programa cria um vídeo vertical (formato TikTok) de curiosidades:

1. O Claude escolhe um tema **inédito** e escreve o roteiro.
2. O ElevenLabs gera a voz.
3. O Claude desenha cada cena (ilustração simples em SVG) e o programa converte em imagem.
4. O Whisper sincroniza a legenda e o FFmpeg monta o vídeo final.

Você só precisa **assistir, ajustar se quiser, e postar**.

---

## Arquivos do projeto

```
canal_curiosidades/
├── criar_video.py        <- o único que você roda
├── gerador_roteiro.py    <- escolhe o tema e escreve o roteiro
├── montador.py           <- monta o vídeo (imagens + voz + legenda + música)
├── requirements.txt      <- lista de programas Python a instalar
├── README.md             <- este arquivo
├── historico.json        <- criado sozinho: temas já usados (NÃO apague)
└── videos/               <- criada sozinha: um vídeo por pasta
    └── 001_nome_do_tema/
        ├── video_final.mp4   <- o vídeo pronto
        ├── roteiro.json      <- texto de cada cena
        ├── audio.mp3         <- voz do ElevenLabs
        ├── imagens/          <- 01.png, 01.svg, 02.png, 02.svg ...
        ├── tempos.json       <- início e fim de cada cena e palavra
        └── legenda.ass       <- legenda (refeita automaticamente)
```

Os três arquivos `.py` precisam ficar **na mesma pasta**.

---

## Instalação (uma vez só, Windows)

1. **Python**: baixe em python.org e, na instalação, marque **"Add Python to PATH"**.
2. **FFmpeg**: abra o terminal e rode `winget install Gyan.FFmpeg`. Depois **feche e abra o terminal**.
3. **Bibliotecas**: dentro da pasta do projeto, rode:
   ```
   pip install -r requirements.txt
   ```
4. **Chave da API do Claude**: crie em console.anthropic.com, coloque crédito e rode:
   ```
   setx ANTHROPIC_API_KEY "sua-chave-aqui"
   ```
5. **Chave do ElevenLabs**: crie no site do ElevenLabs (área Developers) e rode:
   ```
   setx ELEVENLABS_API_KEY "sua-chave-aqui"
   ```
6. **Feche e abra o terminal de novo** (senão as chaves não valem).
7. **Escolha a voz**: no ElevenLabs, escolha uma voz, copie o ID dela e cole na linha `VOZ_ID` no topo do `criar_video.py`.

> Para **monetizar**, o plano grátis do ElevenLabs não serve: ele não inclui licença comercial. O plano Starter inclui.

Na primeira vez que o Whisper rodar, ele baixa o modelo de transcrição (algumas centenas de MB). Isso só acontece uma vez.

---

## Como usar

### Criar um vídeo novo

No terminal, dentro da pasta do projeto:

```
python criar_video.py
```

O programa escolhe o tema sozinho. Quando terminar, abra `videos/NNN_tema/video_final.mp4`, assista e, se estiver bom, poste. A legenda sugerida para o TikTok aparece no final do terminal.

### Escolher o tema você mesmo

```
python criar_video.py --tema "Por que o céu é azul"
```

### Retomar um vídeo que parou no meio

```
python criar_video.py --pasta videos/001_nome_do_tema
```

O programa **não refaz o que já existe**, então não gasta crédito de novo.

---

## Como ajustar um vídeo antes de postar

Depois de qualquer ajuste, rode de novo o comando com `--pasta` (veja acima). Ele refaz só o que mudou.

| Quero ajustar... | O que fazer |
|---|---|
| **Texto errado** (legenda e fala) | Edite o `roteiro.json`. Para mudar a *fala*, apague também o `audio.mp3` |
| **Uma imagem ruim** | Apague o `.png` **e** o `.svg` daquela cena na pasta `imagens/`. Ele redesenha só essa |
| **A voz ou o ritmo** | Apague o `audio.mp3` (os tempos são recalculados sozinhos) |
| **Tempo dos cortes** | Edite os números de `ini` e `fim` das cenas no `tempos.json` |
| **Colocar música** | Coloque um arquivo `musica.mp3` na pasta do vídeo (fica baixinho, abaixo da voz) |
| **Recalcular a sincronia da legenda** | Rode `python montador.py videos/001_tema --refazer-tempos` |

Dá para usar sua própria imagem em uma cena: substitua o `.png` da pasta `imagens/` por outra com o mesmo nome (de preferência 1080x1920).

---

## Configurações que você pode mudar

| Arquivo | Linha | O que controla |
|---|---|---|
| `criar_video.py` | `VOZ_ID` | Qual voz do ElevenLabs usar |
| `criar_video.py` | `ESTILO` | O estilo dos desenhos (cores, composição) |
| `gerador_roteiro.py` | `MODELO` | Qual modelo do Claude usar |
| `gerador_roteiro.py` | `PALAVRAS_MIN` / `PALAVRAS_MAX` | Tamanho do vídeo (90 a 140 palavras = uns 30 a 50 segundos) |
| `gerador_roteiro.py` | `CATEGORIAS` | Assuntos que o canal alterna |
| `montador.py` | `TAMANHO_FONTE`, `MARGEM_INFERIOR` | Tamanho e posição da legenda |
| `montador.py` | `VOLUME_MUSICA`, `ZOOM` | Volume da música e intensidade do zoom |

---

## Custos (estimativa)

Valores em dólar, para 30 vídeos por mês. São **estimativas**: confira os preços atuais nos sites e meça o gasto real no painel de uso depois do primeiro vídeo.

| Item | Por mês |
|---|---|
| ElevenLabs Starter | ~US$ 6 |
| Claude API (roteiro + desenhos) | ~US$ 6 (pode variar de US$ 4,50 a 12) |
| **Total** | **~US$ 12** |

- A **assinatura Claude Pro não é necessária** e não cobre a API. A API é uma conta separada, paga por uso.
- Os desenhos são a parte mais cara. Se o `MODELO` for trocado por um mais barato (Haiku), esse custo cai muito. Teste a qualidade antes.
- Os dois serviços cobram em dólar, e o cartão brasileiro soma IOF e a cotação dele.
- Com 30 vídeos por mês, o Starter do ElevenLabs cabe com pouca folga. Refazer a voz várias vezes pode estourar os créditos.

---

## Problemas comuns

| Mensagem ou sintoma | O que fazer |
|---|---|
| `Faltam as chaves: ...` | Rode os comandos `setx` da instalação e feche e abra o terminal |
| `FFmpeg não encontrado` | Rode `winget install Gyan.FFmpeg` e reabra o terminal |
| `ElevenLabs deu erro 401` | A chave do ElevenLabs está errada |
| `ElevenLabs deu erro` falando de créditos ou cota | Os créditos do mês acabaram ou o plano não permite |
| `ModuleNotFoundError` | Rode `pip install -r requirements.txt` na pasta do projeto |
| Legenda adiantada ou atrasada | Rode `python montador.py videos/001_tema --refazer-tempos` (e confira se o `faster-whisper` está instalado) |
| `Aviso: faster-whisper não instalado` | Rode `pip install faster-whisper`. Sem ele a sincronia da legenda é só aproximada |
| Desenho com defeito | Apague o `.png` e o `.svg` da cena e rode com `--pasta` |
| O programa travou no meio | Rode de novo com `--pasta`. O que já ficou pronto não é refeito |

---

## Observações

- **Confira os fatos** antes de postar. O programa mostra uma lista "Confira antes de postar" com dados que vale checar. A IA pode errar.
- **Não apague o `historico.json`**: é ele que impede o Claude de repetir temas.
- Se você rodar o `gerador_roteiro.py` sozinho, ele cria uma pasta `saidas/`. Pode ignorar: o uso normal passa só pelo `criar_video.py` e pela pasta `videos/`.
- Os desenhos são ilustrações planas e simples feitas pelo Claude. Não são imagens realistas.
- Regras de monetização e de conteúdo gerado por IA mudam. Confira as regras atuais do TikTok para o Brasil antes de contar com a renda.
