← [README](../../README.md)

# Instalação e atualizações

## Windows
1. Baixe o `.exe` em [Releases](https://github.com/otosco/tosco-twitch-drops-mine/releases/latest) e dê dois cliques.
2. Se o SmartScreen avisar, use **Mais informações → Executar assim mesmo**.
3. Mantenha a janela preta aberta enquanto minera. Fechar a janela para o bot.

## Linux / macOS
Baixe `Tosco-Twitch-Drops-Mine-linux` ou `Tosco-Twitch-Drops-Mine-macos`, dê permissão (`chmod +x`) e execute.

## Docker
`docker compose up -d` e abra `http://127.0.0.1:8787`.

## Python
`pip install .` e depois `tosco-drops`.

## Atualizações
O painel avisa quando há versão nova (banner no topo). Os hashes da Twitch se corrigem sozinhos a partir do repositório. Para atualizar o programa, baixe o `.exe` novo e substitua o antigo: seus dados ficam em `%APPDATA%\ToscoDropsMine` e não se perdem.
