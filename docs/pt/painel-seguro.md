← [README](../../README.md)

# Senha do painel e proxy reverso

Por padrão o painel escuta só em `127.0.0.1` (só este computador).

## Expor na rede
Use `--host 0.0.0.0` e defina uma **senha** nos Ajustes (obrigatória fora do localhost). Requisições de outras origens são bloqueadas (CSRF).

## Proxy reverso
Coloque Nginx/Caddy com HTTPS na frente e repasse para a porta 8787. Mantenha a senha ligada.

## Docker
O `docker-compose.yml` publica em `127.0.0.1`. Só mude se souber o que está fazendo.
