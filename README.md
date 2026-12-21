# Tosco Twitch Drops Mine

Minerador de drops da Twitch **sem abrir vídeo**, com painel web, login por código e multi-conta.
Inspirado em [DevilXD/TwitchDropsMiner](https://github.com/DevilXD/TwitchDropsMiner),
[rangermix](https://github.com/rangermix/TwitchDropsMiner) e
[better-drops-miner](https://github.com/hannesweisbach/better-drops-miner).

## Instalar (3 jeitos)

| Jeito | Como |
|---|---|
| **Executável** (Windows/Linux/macOS) | Baixe em *Releases*, execute. O painel abre no navegador. |
| **Docker** | `docker compose up -d` (veja `docker-compose.yml`) |
| **Python 3.10+** | `pip install .` e depois `tosco-drops` |

## Primeiro uso

1. Abra o painel (`http://127.0.0.1:8080`).
2. Clique em **Entrar na Twitch**. Aparece um código de 8 letras.
3. Confirme em `twitch.tv/activate` no seu navegador (2FA funciona normal). **Você nunca digita senha no app**; só o token fica salvo (permissão 600) na pasta de dados.
4. Vincule suas contas de jogo em <https://www.twitch.tv/drops/campaigns> (a Twitch exige; o app não faz isso).
5. Escolha jogos prioritários nas configurações. Pronto.

## O que tem de diferente

- **Hashes autoatualizáveis**: os IDs das consultas da Twitch ficam em `operations.json` (só dados). Quando a Twitch muda e o app recebe `PersistedQueryNotFound`, ele baixa o manifesto novo do repositório, valida o formato e continua, sem você reinstalar. Nunca baixa nem executa código.
- **Multi-conta** (uma por aba/nome), cada uma com token próprio.
- **Painel seguro**: escuta só em `127.0.0.1`; para expor na rede exige senha, e bloqueia POST de outras origens (CSRF).
- Prioridade, exclusão, favoritos/bloqueados, horário de mineração, pausa rápida.
- Notificações Discord/ntfy ao resgatar drop ou perder sessão.
- Aviso de nova versão no painel (consulta a API de releases do GitHub).
- Backoff exponencial, escrita atômica de arquivos, limite de ~3 req/s.

## Ajustes antes de publicar

Os links de atualização (manifesto e releases) apontam para este repositório; se fizer fork, troque `otosco` em `tosco_drops/config.py` e `docker-compose.yml`.

Para lançar: `git tag v0.1.0 && git push --tags`; o workflow gera .exe/Linux/macOS + imagem Docker multi-arquitetura + SHA256.

## Avisos honestos

- Usar bot de drops **contraria os Termos da Twitch** na prática; o risco existe mesmo que você nunca tenha sido punido. Use por sua conta.
- Os hashes embutidos vêm de projetos de referência (out/2026) e **podem estar velhos**; se aparecer "Precisa atualizar hashes", é só publicar um `operations.json` novo no repositório.
- A Twitch pode pedir verificação anti-bot (`integrity`); o app pausa 30 min em vez de insistir.

Veja `docs/MELHORIAS.md` para a análise dos outros projetos e o roadmap.
