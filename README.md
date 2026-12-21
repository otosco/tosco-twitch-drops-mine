# Tosco Twitch Drops Mine

Minerador de drops da Twitch **sem abrir vídeo**, com painel web, login pelo navegador e multi-conta.
Inspirado em [DevilXD/TwitchDropsMiner](https://github.com/DevilXD/TwitchDropsMiner),
[rangermix](https://github.com/rangermix/TwitchDropsMiner) e
[better-drops-miner](https://github.com/hannesweisbach/better-drops-miner).

## Baixar e usar (Windows 10/11)

1. Vá em **[Releases](https://github.com/otosco/tosco-twitch-drops-mine/releases/latest)** e baixe **`ToscoDropsMine-windows.exe`**.
2. Dê dois cliques. Uma janela preta aparece (deixe aberta enquanto minera) e o painel abre no navegador.
3. Se o Windows mostrar "O Windows protegeu o computador" (o arquivo não é assinado digitalmente): **Mais informações → Executar assim mesmo**.

Não precisa instalar Python nem nada. Para parar, feche a janela preta. Os dados ficam em `%APPDATA%\ToscoDropsMine`.

Outras opções: **Linux/macOS** (arquivos na mesma página de Releases), **Docker** (`docker compose up -d`) ou **Python 3.10+** (`pip install .` e depois `tosco-drops`).

## Primeiro uso

1. Abra o painel (`http://127.0.0.1:8787`).
2. Clique em **Entrar na Twitch**: abre uma janela do Chrome/Edge/Brave (perfil limpo). Entre normalmente (senha + 2FA) **na página da Twitch**; a janela fecha sozinha e o app guarda só o token (permissão 600). Sem navegador disponível, há o modo de colar a URL final (`#access_token=…`).
3. Na aba **Jogos → Precisa vincular**, vincule suas contas de jogo (a Twitch exige; o app não faz isso).
4. Na aba **Jogos**, clique na ★ dos jogos que quer primeiro. Pronto: a **Fila de mineração** no Início mostra a ordem.

> Por que navegador e não "login por código"? A Twitch só libera a API de drops para tokens do fluxo do app Android; o token do login por código (TV) autentica mas recebe `dropCampaigns: null`.

## O que tem de diferente

- **Painel simples**: Início (fila e o que está minerando), Jogos (um cartão por jogo, filtro "posso minerar / precisa vincular"), Ajustes (salva sozinho).
- **Hashes autoatualizáveis**: os IDs das consultas da Twitch ficam em `operations.json` (só dados). Quando a Twitch muda e o app recebe `PersistedQueryNotFound`, ele baixa o manifesto novo do repositório, valida o formato e continua, sem você reinstalar. Nunca baixa nem executa código.
- **Multi-conta** (uma por aba/nome), cada uma com token próprio.
- **Painel seguro**: escuta só em `127.0.0.1`; para expor na rede exige senha, e bloqueia POST de outras origens (CSRF).
- Prioridade, exclusão, favoritos/bloqueados, horário de mineração, pausa rápida.
- Notificações Discord/ntfy ao resgatar drop ou perder sessão.
- Aviso de nova versão no painel (consulta a API de releases do GitHub).
- Backoff exponencial, escrita atômica de arquivos, limite de ~6 req/s.

## Ajustes antes de publicar

Os links de atualização (manifesto e releases) apontam para este repositório; se fizer fork, troque `otosco` em `tosco_drops/config.py` e `docker-compose.yml`.

Para lançar: `git tag v0.1.0 && git push --tags`; o workflow gera .exe/Linux/macOS + imagem Docker multi-arquitetura + SHA256.

## Avisos honestos

- Usar bot de drops **contraria os Termos da Twitch** na prática; o risco existe mesmo que você nunca tenha sido punido. Use por sua conta.
- Os hashes embutidos vêm de projetos de referência (out/2026) e **podem estar velhos**; se aparecer "Precisa atualizar hashes", é só publicar um `operations.json` novo no repositório.
- A Twitch pode pedir verificação anti-bot (`integrity`); o app pausa 30 min em vez de insistir.

Veja `docs/MELHORIAS.md` para a análise dos outros projetos e o roadmap.
