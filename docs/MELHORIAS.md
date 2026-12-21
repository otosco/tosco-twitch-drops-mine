# Análise dos projetos e melhorias

## O que cada projeto faz de melhor

| Projeto | Ponto forte | Limitação |
|---|---|---|
| DevilXD/TwitchDropsMiner (3,5k★, Python) | Referência: mineração sem vídeo, websocket para até 199 canais, validação de tags | GUI desktop (tkinter); sem Docker/headless; uma conta; login por cookie/navegador |
| rangermix/TwitchDropsMiner (Python) | Painel web, Docker, histórico/CSV, horários, pausa, Telegram/Discord, senha do painel | Docker-first; sem executável simples |
| hannesweisbach/better-drops-miner | Headless + painel local, favoritos, prioridades, Kick, tray, `.exe` | Fork dependente do upstream |
| rakijah/AutoLurk (Go) | <20 MB RAM, multi-conta, ntfy, pontos de canal/streaks | Foco em pontos, não em drops |
| Dropster, ohne-b, SunkwiBOT (Rust) | Binário único, login por device-code | Menos maduros |

## Por que eles "se autocorrigem"

Não é IA: a Twitch usa *persisted queries* (hash SHA-256 de cada consulta GraphQL) e troca os hashes e a versão do app. O mantenedor atualiza `constants.py` e publica release; o app só avisa. Aqui o hash fica em **dados** (`operations.json`) e o app baixa a correção sozinho (validada, sem executar código). Isso reduz o tempo fora do ar de dias para minutos.

## Melhores práticas aplicadas

1. Device-code login (nunca senha), token em arquivo 600, escrita atômica.
2. Painel só em localhost; senha obrigatória fora dele; anti-CSRF.
3. Hashes como dados; validação estrita do manifesto; sem auto-update de código.
4. Rate limit, retry com backoff, parada inteligente em anti-bot.
5. Lógica pura separada da rede, com testes (12) e CI em 3 SO.
6. Release automatizado com checksums e Docker multi-arch.

## Roadmap sugerido

- [ ] Websocket (PubSub) para progresso em tempo real em vez de polling de 1 min
- [ ] Histórico de resgates + exportar CSV
- [ ] Tray icon no Windows
- [ ] Assinatura (minisign) do manifesto remoto
- [ ] Verificação de tags/ACL como o DevilXD antes de assistir
- [ ] Telegram, i18n (pt-BR/en)
- [ ] Kick drops
