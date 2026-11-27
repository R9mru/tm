# Speak Right — projeto combinado e revisado

## Conteúdo
- `main.py`: versão gráfica Tkinter, com seleção de modo e dificuldade, emojis por palavra, gravação, reconhecimento e pontuação.
- `modo_console.py`: versão de terminal derivada do código-base fornecido.
- `vocabulario.json`: biblioteca local PT → EN (90 itens, dois modos e três níveis).
- `requirements.txt`: dependências.

## Modos
- **Palavras comuns**
- **Gamer**: termos associados a Minecraft, Terraria e Roblox

Cada modo tem fácil, médio e difícil. A biblioteca mantém 15 itens por nível e modo (90 no total).

## Tradução
Google Translate e `googletrans` foram removidos. O jogo compara a fala reconhecida com a tradução local e possíveis respostas alternativas no `vocabulario.json`. Não há chamadas de tradução externa.

## Reconhecimento de voz
O reconhecimento de fala é feito via SpeechRecognition com serviço online de reconhecimento Google (não é Google Translate) e requer internet. A falta de internet/indisponibilidade do serviço não penaliza; a partida pode ser retomada na mesma pergunta na interface gráfica ou encerra sem penalidade na versão de terminal.

## Regras
- Acerto: +1 ponto.
- Resposta errada ou fala não entendida: +1 erro.
- 3 erros: fim de jogo.
- Falha de microfone ou reconhecimento de serviço: sem penalidade.

## Instalação (Windows)
Abra o terminal na pasta e execute:
```bash
python -m pip install -r requirements.txt
```

## Execução
Interface gráfica:
```bash
python main.py
```
Terminal:
```bash
python modo_console.py
```


## Interface estilizada
A versão gráfica foi redesenhada com painel escuro, cartões de seleção, indicadores de pontos/erros, barra de progresso e estado de gravação. O reconhecimento é executado em thread para manter a janela responsiva. As traduções continuam no vocabulario.json local; Google Translate/googletrans não são usados.
